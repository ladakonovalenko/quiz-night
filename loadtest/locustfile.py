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

Every answer a team should send ends in exactly one outcome, printed at the end and saved
as <csv prefix>_answers.json (--csv given):
    accepted | rejected:<reason> | server error:<code> | connection lost
    | no reply (nothing by the time the answer was revealed)
    | send failed | not sent (the team never got the question or never sent)
With --metrics-urls (each instance's /metrics, reached directly, not through nginx) the
server's own view is added: rejected answers split by whether they REACHED the server
before or after the deadline (quiz_answer_rejections_total), and the lock wait.

Run (all users come from one IP, so the servers need REST_JOIN_PER_MINUTE and
WS_HANDSHAKES_PER_MINUTE above the number of teams; --run-time is a safety stop):
    locust -f loadtest/locustfile.py --headless -u 30 -r 30 --host http://localhost:8000 \
        --run-time 10m --csv results/one --only-summary
"""

import json
import logging
import random
import re
import statistics
import threading
import time
import uuid
from collections import Counter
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
    outcomes: ClassVar[Counter[str]] = Counter()
    expected = 0  # answers the run should produce: teams x questions
    lead_ms: ClassVar[list[float]] = []  # client: ms before ends_at an answer was sent
    metrics_before: ClassVar[dict[str, dict[str, float]]] = {}


def _outcome(name: str) -> None:
    with RUN.lock:
        RUN.outcomes[name] += 1


RUN = Run()


@events.init_command_line_parser.add_listener
def _options(parser: Any) -> None:
    parser.add_argument("--questions", type=int, default=5, help="questions in each game")
    parser.add_argument("--answer-time", type=int, default=10, help="seconds per question")
    parser.add_argument("--before", type=float, default=2.0, help="answer this many s early")
    parser.add_argument("--teams-per-game", type=int, default=50, help="the server allows 50")
    parser.add_argument("--seed", type=int, default=1, help="fixes the per-team send jitter")
    parser.add_argument(
        "--metrics-urls",
        default="",
        help="comma-separated /metrics URLs of every instance, for the server's view",
    )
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


_SAMPLE = re.compile(r"^(quiz_[a-z_]+)(\{[^}]*\})? ([0-9.e+-]+)$")


def _scrape(url: str) -> dict[str, float]:
    """The quiz_* samples of one /metrics page: 'name{labels}' -> value."""
    text = requests.get(url, timeout=10).text
    samples = {}
    for line in text.splitlines():
        match = _SAMPLE.match(line)
        if match:
            samples[match.group(1) + (match.group(2) or "")] = float(match.group(3))
    return samples


def _server_delta(urls: list[str]) -> dict[str, float]:
    """quiz_* counters over the run, summed over all instances."""
    total: Counter[str] = Counter()
    for url in urls:
        after = _scrape(url)
        before = RUN.metrics_before.get(url, {})
        for key, value in after.items():
            total[key] += value - before.get(key, 0.0)
    return dict(total)


@events.test_stop.add_listener
def _report(environment: Environment, **_: Any) -> None:
    options = environment.parsed_options
    assert options is not None
    with RUN.lock:
        outcomes = Counter(RUN.outcomes)
        lead = list(RUN.lead_ms)
    sent = sum(outcomes.values())
    outcomes["not sent"] = max(0, RUN.expected - sent)
    report: dict[str, Any] = {"expected": RUN.expected, "outcomes": dict(outcomes)}
    if lead:
        report["client_lead_ms"] = {
            "min": min(lead),
            "median": statistics.median(lead),
            "max": max(lead),
        }
    urls = [u for u in options.metrics_urls.split(",") if u]
    if urls:
        delta = _server_delta(urls)
        rejections = {
            key.removeprefix("quiz_answer_rejections_total"): value
            for key, value in delta.items()
            if key.startswith("quiz_answer_rejections_total") and value
        }
        report["server"] = {
            "accepted": delta.get('quiz_answers_total{result="accepted"}', 0.0),
            "rejected": delta.get('quiz_answers_total{result="rejected"}', 0.0),
            "rejections": rejections,
            "lock_wait_count": delta.get("quiz_game_lock_wait_seconds_count", 0.0),
            "lock_wait_sum_s": delta.get("quiz_game_lock_wait_seconds_sum", 0.0),
            "lock_wait_over_1s": delta.get("quiz_game_lock_wait_seconds_count", 0.0)
            - delta.get('quiz_game_lock_wait_seconds_bucket{le="1.0"}', 0.0),
            "lock_wait_over_2s": delta.get("quiz_game_lock_wait_seconds_count", 0.0)
            - delta.get('quiz_game_lock_wait_seconds_bucket{le="2.0"}', 0.0),
        }
    print("ANSWERS " + json.dumps(report, sort_keys=True))
    prefix = getattr(options, "csv_prefix", None)
    if prefix:
        with open(f"{prefix}_answers.json", "w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, sort_keys=True)


@events.test_start.add_listener
def _create_games(environment: Environment, **_: Any) -> None:
    try:
        _setup(environment)
    except Exception:
        # Without games every team fails at once and the run would idle until --run-time.
        logging.getLogger(__name__).exception("Setting up the games failed: stopping")
        if environment.runner is not None:
            gevent.spawn_later(0.1, environment.runner.quit)
        raise


def _setup(environment: Environment) -> None:
    options = environment.parsed_options
    assert options is not None
    RUN.outcomes.clear()
    RUN.lead_ms.clear()
    RUN.expected = options.num_users * options.questions
    RUN.metrics_before = {u: _scrape(u) for u in options.metrics_urls.split(",") if u}
    RUN.host_url = (environment.host or "http://localhost:8000").rstrip("/")
    users, per_game = options.num_users, options.teams_per_game
    unique = uuid.uuid4().hex[:10]
    session = requests.Session()
    session.post(
        f"{RUN.host_url}/auth/register",
        json={
            "email": f"load-{unique}@example.com",
            # Not like the email: the server refuses passwords similar to it (S-10).
            "password": f"night-quiz-{uuid.uuid4().hex}",
            "display_name": "Load host",
        },
        timeout=10,
    ).raise_for_status()
    # The token arrives as an httpOnly cookie (S-08): a program sends it as a Bearer header.
    token = session.cookies["qn_access"]
    session.cookies.clear()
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
    ticket = requests.post(  # a one-time ticket for the host's socket (S-08)
        f"{RUN.host_url}/auth/ws-ticket",
        json={"game_code": game.code},
        headers={"Authorization": f"Bearer {game.host_token}"},
        timeout=30,
    ).json()["ticket"]
    ws = websocket.create_connection(
        _ws_url(game.code, f"ticket={ticket}"), timeout=60, suppress_origin=True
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
            index = RUN.next_team
            RUN.next_team += 1
        seed = self.environment.parsed_options.seed  # type: ignore[union-attr]
        self.random = random.Random(seed * 100_003 + index)  # the same jitter every run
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
        self.ends_at: dict[int, float] = {}  # question id -> deadline on our clock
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
                # The socket closed (a storm, the end of the run) or sent something unreadable.
                for _ in list(self.pending):
                    self.pending.popitem()
                    _outcome("connection lost")
                return
            received = time.time()
            kind, payload = message["type"], message["payload"]
            if kind == "question_started":
                question = payload["question"]
                sent = self.game.started_sent_at.get(question["number"])
                if sent:
                    _fire(env, "question_started fan-out", (received - sent) * 1000)
                offset_ms = payload["server_now"] - received * 1000  # server clock - ours
                send_at = (payload["ends_at"] - before_ms - offset_ms) / 1000
                self.ends_at[question["id"]] = (payload["ends_at"] - offset_ms) / 1000
                gevent.spawn_later(
                    max(0.0, send_at - time.time()) + self.random.uniform(0, 0.05),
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
                    _outcome("accepted")
            elif kind == "answer_rejected":
                for question_id, sent in list(self.pending.items()):
                    self.pending.pop(question_id)
                    _fire(env, "submit -> accepted", (received - sent) * 1000, payload["reason"])
                    _outcome(f"rejected:{payload['reason']}")
            elif kind == "error":
                # A server-side error in reply to our answer (rate limit, internal error, lost
                # state): only answers are sent by teams, so it belongs to the pending one.
                for question_id, sent in list(self.pending.items()):
                    self.pending.pop(question_id)
                    reason = f"server error:{payload.get('code', '?')}"
                    _fire(env, "submit -> accepted", (received - sent) * 1000, reason)
                    _outcome(reason)
            elif kind == "question_closed":
                if self.close_due is not None:  # we saw this question start
                    _fire(env, "timer close lag", max(0.0, received - self.close_due) * 1000)
                # Not the end of a pending answer: one that arrived in time may still be
                # accepted after the close (it waited for the game lock).
            elif kind in ("answer_revealed", "game_finished"):
                for question_id, sent in list(self.pending.items()):  # never answered
                    self.pending.pop(question_id)
                    _fire(env, "submit -> accepted", (received - sent) * 1000, "no reply")
                    _outcome("no reply")

    def _answer(self, question_id: int, number: int) -> None:
        now = time.time()
        ends_at = self.ends_at.get(question_id)
        if ends_at is not None:
            with RUN.lock:
                RUN.lead_ms.append((ends_at - now) * 1000)
        self.pending[question_id] = now
        try:
            self.ws.send(
                json.dumps(
                    {
                        "type": "submit_answer",
                        "payload": {"question_id": question_id, "text": f"answer {number}"},
                    }
                )
            )
        except (websocket.WebSocketException, OSError):
            self.pending.pop(question_id, None)
            _outcome("send failed")
