"""Locust: teams answer 2 seconds before the deadline, all at once.

Scenario (real games: one per --teams-per-game teams):
    1. test_start: a host account, a quiz with --questions questions (--answer-time seconds
       each) and one game per 50 teams are created through the REST API.
    2. Every Locust user is a team: it joins over REST and opens its WebSocket.
    3. When all its teams are connected, a host greenlet starts each game. For every question
       each team waits until --before seconds are left (on the SERVER clock, from the
       timer in question_started) and sends its answer: the burst at the end of a question.
    4. The server's timer closes the question; the host opens the review, accepts the one
       group, reveals the answer and moves on. After the last question the run stops.

Measured (Locust "requests", type WS):
    join -> lobby snapshot      REST join + socket -> the first snapshot; a team counts as
                                ready only then (failure = the game had already started)
    submit -> accepted          the round trip of an answer (failure = rejected or no reply)
    question_started fan-out    host sends start/next -> a team receives the question
    reconnect -> snapshot       (--storm-question N) all teams reconnect at once 1 s into
                                question N: socket closed -> snapshot received again
    timer close lag             how late question_closed arrives after the question's time
                                (counted from receiving question_started + remaining_ms;
                                below 0 is shown as 0)

Run (all users come from one IP, so the servers need REST_JOIN_PER_MINUTE and
WS_HANDSHAKES_PER_MINUTE above the number of teams; --run-time is a safety stop):
    locust -f loadtest/locustfile.py --headless -u 30 -r 30 --host http://localhost:8000 \
        --run-time 10m --csv results/one --only-summary
"""

import json
import random
import threading
import time
import uuid
from typing import Any, ClassVar

import gevent
import requests
import websocket
from locust import User, constant, events, task
from locust.env import Environment

# ---------- shared state of the run ----------


class Game:
    """One game of the run: at most --teams-per-game teams (the server allows 50)."""

    def __init__(self, code: str, host_token: str, expected: int) -> None:
        self.code = code
        self.host_token = host_token
        self.expected = expected
        self.connected = 0
        self.started_sent_at: dict[int, float] = {}  # question number -> host send time


class Run:
    host_url = ""
    games: ClassVar[list[Game]] = []
    next_team = 0
    lock = threading.Lock()


RUN = Run()


@events.init_command_line_parser.add_listener
def _options(parser: Any) -> None:
    parser.add_argument("--questions", type=int, default=5, help="questions in each game")
    parser.add_argument("--answer-time", type=int, default=10, help="seconds per question")
    parser.add_argument("--before", type=float, default=2.0, help="answer this many s early")
    parser.add_argument("--teams-per-game", type=int, default=50, help="the server allows 50")
    parser.add_argument(
        "--storm-question",
        type=int,
        default=0,
        help="reconnect storm: 1 s into this question every team drops its socket and "
        "reconnects at the same moment (0 = off)",
    )


def _ws_url(code: str, query: str) -> str:
    return f"{RUN.host_url.replace('http', 'ws', 1)}/ws/games/{code}?{query}"


def _fire(env: Environment, name: str, ms: float, error: str | None = None) -> None:
    env.events.request.fire(
        request_type="WS",
        name=name,
        response_time=ms,
        response_length=0,
        exception=RuntimeError(error) if error else None,
        context={},
    )


@events.test_start.add_listener
def _create_games(environment: Environment, **_: Any) -> None:
    options = environment.parsed_options
    assert options is not None
    RUN.host_url = (environment.host or "http://localhost:8000").rstrip("/")
    users, per_game = options.num_users, options.teams_per_game
    unique = uuid.uuid4().hex[:10]
    session = requests.Session()
    token = session.post(
        f"{RUN.host_url}/auth/register",
        json={
            "email": f"load-{unique}@example.com",
            "password": f"load-pass-{unique}",
            "display_name": "Load host",
        },
        timeout=10,
    ).json()["access_token"]
    session.headers["Authorization"] = f"Bearer {token}"
    quiz = session.post(f"{RUN.host_url}/quizzes", json={"title": f"Load {unique}"}).json()
    round_ = session.post(f"{RUN.host_url}/quizzes/{quiz['id']}/rounds", json={"title": "R"}).json()
    for n in range(1, options.questions + 1):
        session.post(
            f"{RUN.host_url}/rounds/{round_['id']}/questions",
            json={
                "text": f"Q{n}",
                "correct_answer": f"answer {n}",
                "answer_time_sec": options.answer_time,
            },
        ).raise_for_status()
    RUN.games, RUN.next_team = [], 0
    for first in range(0, users, per_game):
        game = session.post(f"{RUN.host_url}/games", json={"quiz_id": quiz["id"]}).json()
        RUN.games.append(Game(game["code"], token, min(per_game, users - first)))
    for game in RUN.games:
        gevent.spawn(_host, environment, game)


# ---------- the host (one per game) ----------


def _host(env: Environment, game: Game) -> None:
    try:
        _play(game)
    except Exception as error:  # noqa: BLE001 - any failure ends this game and is reported
        env.events.request.fire(
            request_type="WS",
            name="host drives the game",
            response_time=0,
            response_length=0,
            exception=error,
            context={},
        )
    with RUN.lock:
        game.expected = -1  # this game is over, one way or another
        everyone_done = all(g.expected == -1 for g in RUN.games)
    if everyone_done:
        gevent.sleep(2)  # let the teams receive the final
        if env.runner is not None:
            env.runner.quit()


def _play(game: Game) -> None:
    deadline = time.monotonic() + 120
    while game.connected < game.expected and time.monotonic() < deadline:
        gevent.sleep(0.2)
    ws = websocket.create_connection(
        _ws_url(game.code, f"token={game.host_token}"), timeout=60, suppress_origin=True
    )

    def send(type_: str, payload: dict[str, Any] | None = None) -> None:
        ws.send(json.dumps({"type": type_, "payload": payload or {}}))

    number = 1
    game.started_sent_at[number] = time.time()
    send("host:start_game")
    try:
        while True:
            raw = ws.recv()
            if not raw:
                raise ConnectionError(f"the server closed the host socket of {game.code}")
            message = json.loads(raw)
            kind, payload = message["type"], message["payload"]
            if kind == "question_closed":
                send("host:open_review")
            elif kind == "review_ready":
                for group in payload["groups"]:
                    send("host:judge", {"group_id": group["id"], "is_correct": True})
                    gevent.sleep(0.25)  # the host's own limit is 5 messages a second
                send("host:reveal_answer")
            elif kind == "answer_revealed":
                gevent.sleep(0.5)
                number += 1
                game.started_sent_at[number] = time.time()
                send("host:next")  # after the last question: the final
            elif kind == "game_finished":
                return
    finally:
        ws.close()


# ---------- a team ----------


class Team(User):
    wait_time = constant(1)

    def on_start(self) -> None:
        per_game = self.environment.parsed_options.teams_per_game  # type: ignore[union-attr]
        with RUN.lock:
            self.game = RUN.games[RUN.next_team // per_game]
            RUN.next_team += 1
        name = f"Team {uuid.uuid4().hex[:8]}"
        response = requests.post(
            f"{RUN.host_url}/join/{self.game.code}", json={"name": name}, timeout=30
        )
        response.raise_for_status()
        self.token = response.json()["team_token"]
        self.close_due: float | None = None  # set by question_started
        self.joined_at = time.time()
        self.ws = self._connect()
        # Ready only with the snapshot: the server accepts the socket before it checks the
        # token and loads the game, so the handshake alone is too early to start the game.
        first = json.loads(self.ws.recv())
        phase = first["payload"]["game"]["phase"] if first["type"] == "snapshot" else first["type"]
        error = None if phase == "lobby" else f"got {phase} instead of the lobby"
        waited_ms = (time.time() - self.joined_at) * 1000
        _fire(self.environment, "join -> lobby snapshot", waited_ms, error)
        self.pending: dict[int, float] = {}  # question id -> local time the answer was sent
        with RUN.lock:
            self.game.connected += 1
        self.reader = gevent.spawn(self._read)

    def _connect(self) -> websocket.WebSocket:
        return websocket.create_connection(
            _ws_url(self.game.code, f"team_token={self.token}"), timeout=120, suppress_origin=True
        )

    def _storm(self) -> None:
        """Drop the socket and reconnect, like every phone after the venue's Wi-Fi blips."""
        env = self.environment
        self.ws.close()  # the reader ends on its own
        started = time.time()
        try:
            self.ws = self._connect()
            first = json.loads(self.ws.recv())
            if first["type"] != "snapshot":
                raise RuntimeError(f"first message {first['type']}")
        except Exception as error:  # noqa: BLE001 - every failure is a failed reconnect
            _fire(env, "reconnect -> snapshot", (time.time() - started) * 1000, repr(error))
            return
        _fire(env, "reconnect -> snapshot", (time.time() - started) * 1000)
        self.reader = gevent.spawn(self._read)

    def on_stop(self) -> None:
        self.reader.kill()
        self.ws.close()

    @task
    def idle(self) -> None:
        """Everything happens in the reader; Locust only keeps the user alive."""

    def _read(self) -> None:
        env = self.environment
        before_ms = (env.parsed_options.before if env.parsed_options else 2.0) * 1000
        while True:
            try:
                message = json.loads(self.ws.recv())
            except (websocket.WebSocketException, OSError, ValueError):
                return  # the socket closed (end of the run) or sent something unreadable
            received = time.time()
            kind, payload = message["type"], message["payload"]
            if kind == "question_started":
                question = payload["question"]
                sent = self.game.started_sent_at.get(question["number"])
                if sent:
                    _fire(env, "question_started fan-out", (received - sent) * 1000)
                offset_ms = payload["server_now"] - received * 1000  # server clock - ours
                send_at = (payload["ends_at"] - before_ms - offset_ms) / 1000
                gevent.spawn_later(
                    max(0.0, send_at - time.time()) + random.uniform(0, 0.05),
                    self._answer,
                    question["id"],
                    question["number"],
                )
                storm = env.parsed_options.storm_question if env.parsed_options else 0
                if storm and question["number"] == storm:
                    gevent.spawn_later(1.0, self._storm)
                # Time the question should last, counted from when we received it: the
                # network delay of both messages cancels out of the lag below.
                self.close_due = received + payload["remaining_ms"] / 1000
            elif kind == "answer_accepted":
                sent = self.pending.pop(payload["question_id"], None)
                if sent is not None:
                    _fire(env, "submit -> accepted", (received - sent) * 1000)
            elif kind == "answer_rejected":
                for question_id, sent in list(self.pending.items()):
                    self.pending.pop(question_id)
                    _fire(env, "submit -> accepted", (received - sent) * 1000, payload["reason"])
            elif kind == "question_closed":
                if self.close_due is not None:  # we saw this question start
                    _fire(env, "timer close lag", max(0.0, received - self.close_due) * 1000)
                for question_id, sent in list(self.pending.items()):  # never answered
                    self.pending.pop(question_id)
                    _fire(env, "submit -> accepted", (received - sent) * 1000, "no reply")

    def _answer(self, question_id: int, number: int) -> None:
        self.pending[question_id] = time.time()
        self.ws.send(
            json.dumps(
                {
                    "type": "submit_answer",
                    "payload": {"question_id": question_id, "text": f"answer {number}"},
                }
            )
        )
