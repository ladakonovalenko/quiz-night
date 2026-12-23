"""How many bytes the host receives while judging a review: full groups vs deltas (N-02).

50 teams answer from a fixed list of 20 authors (30 % with a stray digit), the host opens
the review and judges every group one by one. Prints the bytes of review_ready and, per
verdict, of the old full message and of the new review_groups_updated delta.

    cd backend
    DJANGO_SETTINGS_MODULE=config.settings.test python ../scripts/measure_review_size.py
"""

import json
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from games.engine import commands as c  # noqa: E402
from games.engine.clock import FakeClock  # noqa: E402
from games.engine.commands import Actor  # noqa: E402
from games.engine.engine import apply  # noqa: E402
from games.engine.messages import groups_payload  # noqa: E402
from games.engine.state import GameState, QuestionData, TeamState, new_game_state  # noqa: E402

AUTHORS = [
    "Франко", "І. Франко", "франко", "Шевченко", "Т. Шевченко", "Леся Українка", "Українка",
    "Котляревський", "Сковорода", "Стус", "Куліш", "Коцюбинський", "Нечуй-Левицький",
    "Мирний", "Квітка", "Гончар", "Довженко", "Тичина", "Рильський", "Хвильовий",
]  # fmt: skip


def wire_bytes(payload: dict[str, Any]) -> int:
    """Size of the message as the server sends it (compact JSON, UTF-8)."""
    data = {"type": "review_groups_updated", "payload": payload}
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())


def new_game(teams: tuple[int, ...]) -> GameState:
    question = QuestionData(
        id=11, round_number=1, round_title="R", number_in_round=1, text="Хто автор?",
        correct_answer="Іван Франко", accepted_variants=(), answer_time_sec=30, points=1,
        explanation="",
    )  # fmt: skip
    return new_game_state(
        game_id=1, code="SIZE01", host_id=1, quiz_title="Size", similarity_threshold=85,
        questions=[question], teams=[TeamState(id=t, name=f"Команда {t}") for t in teams],
    )  # fmt: skip


def main() -> None:
    rng = random.Random(7)
    teams = tuple(range(1000, 1050))
    clock, host = FakeClock(), Actor.host(1)
    state = apply(new_game(teams), c.StartGame(), host, clock.now()).state
    for team in teams:
        stray = "" if rng.random() < 0.7 else f" {rng.randint(1, 9)}"
        answer = c.SubmitAnswer(11, rng.choice(AUTHORS) + stray)
        state = apply(state, answer, Actor.team(team), clock.now()).state
    state = apply(state, c.CloseQuestion(), host, clock.now()).state
    opened = apply(state, c.OpenReview(), host, clock.now())
    state, review = opened.state, opened.messages[0].payload

    old, new = [], []
    for group in list(state.groups):
        judged = apply(state, c.Judge(is_correct=True, group_id=group.id), host, clock.now())
        state = judged.state
        new.append(wire_bytes(judged.messages[0].payload))
        full = {"question_id": review["question_id"], "groups": groups_payload(state)}
        old.append(wire_bytes(full))

    print(f"teams: {len(teams)}, groups: {len(state.groups)}")
    print(f"review_ready (on opening, unchanged): {wire_bytes(review)} B")
    print(f"per verdict, average: before {sum(old) // len(old)} B, after {sum(new) // len(new)} B")
    print(f"judging every group: before {sum(old)} B, after {sum(new)} B")


if __name__ == "__main__":
    main()
