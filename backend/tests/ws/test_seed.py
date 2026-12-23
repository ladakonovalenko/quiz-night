"""scripts/seed.py: the demo quiz is valid, idempotent and playable from start to finish.

The seed talks to the public REST API, so here it runs against the app itself
(TestClient is an httpx.Client). The full game then goes over WebSocket.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from starlette.testclient import TestClient

from games.engine.clock import FakeClock
from tests.ws.helpers import ok, receive_until, send, snapshot, ws_ticket

SEED_PATH = Path(__file__).resolve().parents[3] / "scripts" / "seed.py"
EMAIL, PASSWORD, NAME = "demo@example.com", "demo-password-123", "Демо-ведучий"

# The seed is about data, not about the state store: the memory backend is enough.
pytestmark = pytest.mark.parametrize("backend", ["memory"], indirect=True)


def load_seed() -> ModuleType:
    spec = importlib.util.spec_from_file_location("seed", SEED_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seed_module = load_seed()


def run_seed(tc: TestClient):
    return seed_module.seed(tc, EMAIL, PASSWORD, NAME)


def auth(tc: TestClient) -> dict[str, str]:
    ok(tc.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}))
    token = tc.cookies["qn_access"]  # the token is an httpOnly cookie now (S-08)
    tc.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def test_seed_creates_two_rounds_of_five_valid_questions(tc: TestClient) -> None:
    result = run_seed(tc)
    assert result.created is True

    quiz = ok(tc.get(f"/quizzes/{result.quiz_id}", headers=auth(tc)))
    assert quiz["title"] == seed_module.QUIZ_TITLE
    assert quiz["default_answer_time_sec"] == 45
    assert quiz["similarity_threshold"] == 85
    assert [r["position"] for r in quiz["rounds"]] == [1, 2]
    assert [len(r["questions"]) for r in quiz["rounds"]] == [5, 5]

    for round_ in quiz["rounds"]:
        assert round_["title"].strip()
        assert [q["position"] for q in round_["questions"]] == [1, 2, 3, 4, 5]
        for q in round_["questions"]:
            assert q["text"].strip() and q["correct_answer"].strip()
            assert q["points"] >= 1
            assert all(v.strip() for v in q["accepted_variants"])
            assert q["correct_answer"] not in q["accepted_variants"]


def test_seed_twice_keeps_one_quiz(tc: TestClient) -> None:
    first = run_seed(tc)
    second = run_seed(tc)  # logs in instead of registering, finds the quiz

    assert second.created is False
    assert second.quiz_id == first.quiz_id
    titles = [q["title"] for q in ok(tc.get("/quizzes", headers=auth(tc)))]
    assert titles.count(seed_module.QUIZ_TITLE) == 1


def test_seed_reports_api_errors_instead_of_exiting(tc: TestClient) -> None:
    with pytest.raises(seed_module.SeedError, match="Error 422"):
        seed_module.seed(tc, "not-an-email", PASSWORD, NAME)


def test_demo_quiz_plays_from_lobby_to_podium(tc: TestClient, clock: FakeClock) -> None:
    """Two teams play all 10 questions. Team A always types the correct answer;
    team B types an accepted variant when there is one, otherwise a wrong answer.
    The grouping must mark both kinds of right answers as likely correct."""
    quiz_id = run_seed(tc).quiz_id
    headers = auth(tc)
    rounds = ok(tc.get(f"/quizzes/{quiz_id}", headers=headers))["rounds"]
    questions = [q for r in rounds for q in r["questions"]]
    game = ok(tc.post("/games", json={"quiz_id": quiz_id}, headers=headers), 201)
    code = game["code"]
    teams = {
        name: ok(tc.post(f"/join/{code}", json={"name": name}), 201)
        for name in ("Знавці", "Сміливці")
    }
    a_id, b_id = teams["Знавці"]["team_id"], teams["Сміливці"]["team_id"]
    expected_a = expected_b = 0

    host_token = headers["Authorization"].removeprefix("Bearer ")
    with (
        tc.websocket_connect(f"/ws/games/{code}?ticket={ws_ticket(tc, host_token, code)}") as host,
        tc.websocket_connect(f"/ws/games/{code}?team_token={teams['Знавці']['team_token']}") as a,
        tc.websocket_connect(f"/ws/games/{code}?team_token={teams['Сміливці']['team_token']}") as b,
    ):
        for ws in (host, a, b):
            assert snapshot(ws)["game"]["phase"] == "lobby"

        send(host, "host:start_game")
        for index, q in enumerate(questions):
            started = receive_until(a, "question_started")
            assert started["question"]["id"] == q["id"]
            assert started["remaining_ms"] == (q["answer_time_sec"] or 45) * 1000

            b_text = q["accepted_variants"][0] if q["accepted_variants"] else "зовсім не те"
            b_right = bool(q["accepted_variants"])
            clock.advance(seconds=5)
            send(a, "submit_answer", {"question_id": q["id"], "text": q["correct_answer"]})
            receive_until(a, "answer_accepted")
            send(b, "submit_answer", {"question_id": q["id"], "text": b_text})
            receive_until(b, "answer_accepted")

            send(host, "host:close_question")
            send(host, "host:open_review")
            review = receive_until(host, "review_ready")
            assert review["question_id"] == q["id"]
            groups = review["groups"]

            def likely(team_id: int, groups=groups) -> bool:
                return next(g for g in groups if team_id in g["team_ids"])["likely_correct"]

            assert likely(a_id), q["correct_answer"]
            assert likely(b_id) is b_right, b_text

            # Every verdict sends the host the groups it touched: read them, so the next
            # question's review is not confused with this one.
            send(host, "host:judge", {"team_ids": [a_id], "is_correct": True})
            receive_until(host, "review_groups_updated")
            send(host, "host:judge", {"team_ids": [b_id], "is_correct": b_right})
            judged = receive_until(host, "review_groups_updated")["groups"]
            assert judged and all(g["verdict"] != "pending" for g in judged)
            send(host, "host:reveal_answer")
            assert receive_until(a, "answer_revealed")["correct_answer"] == q["correct_answer"]
            receive_until(b, "answer_revealed")
            expected_a += q["points"]
            expected_b += q["points"] if b_right else 0

            send(host, "host:next")
            if index == len(questions) - 1:
                final = receive_until(host, "game_finished")["leaderboard"]

    scores = {t["name"]: t["score"] for t in final}
    assert scores == {"Знавці": expected_a, "Сміливці": expected_b}
    assert expected_a > expected_b > 0  # the seed has questions with and without variants
