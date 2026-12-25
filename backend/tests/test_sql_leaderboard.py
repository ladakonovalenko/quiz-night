"""games/sql.py: the leaderboard in raw SQL (a CTE and window functions) must give
exactly what the engine gives: places with ties (1, 1, 3), the order of tied teams,
teams without answers at 0."""

import pytest

from accounts.models import Host
from common.security import hash_token
from games import sql
from games.engine.scoring import leaderboard_now
from games.models import Answer, Game, GameStatus, Team
from quizzes.models import Question, Quiz, Round
from realtime.state_loader import build_state

pytestmark = pytest.mark.django_db


def game_with(points: dict[str, list[int]]) -> Game:
    host = Host.objects.create_user("lb@example.com", "password1", display_name="H")
    quiz = Quiz.objects.create(host=host, title="Q")
    round_ = Round.objects.create(quiz=quiz, position=1, title="R")
    questions = [
        Question.objects.create(round=round_, position=n, text=f"q{n}", correct_answer="a")
        for n in range(1, 4)
    ]
    game = Game.objects.create(
        quiz=quiz, host=host, code="LBLBLB", screen_token_hash=hash_token("s"),
        status=GameStatus.FINISHED, phase="finished",
    )  # fmt: skip
    for name, per_question in points.items():
        team = Team.objects.create(
            game=game, name=name, name_key=name.casefold(), token_hash=hash_token(name)
        )
        for question, value in zip(questions, per_question, strict=False):
            Answer.objects.create(
                game=game, question=question, team=team, raw_text="a", normalized_text="a",
                is_correct=value > 0, points_awarded=value,
            )  # fmt: skip
    return game


def engine_rows(game: Game) -> list[tuple[int, int, str, int]]:
    return [(s.place, s.team_id, s.name, s.score) for s in leaderboard_now(build_state(game))]


def sql_rows(game: Game) -> list[tuple[int, int, str, int]]:
    return [(r.place, r.team_id, r.name, r.score) for r in sql.leaderboard(game.id)]


def test_ties_share_a_place_and_are_ordered_by_name() -> None:
    game = game_with(
        {
            "Сови": [1, 1, 0],
            "котики": [1, 0, 1],  # the same 2 points: lower case sorts with the others
            "Ведмеді": [1, 1, 1],
            "alpha": [0, 0, 0],
            "Beta": [],  # joined, never answered: 0 points, still listed
        }
    )
    assert sql_rows(game) == engine_rows(game)
    assert [r[0] for r in sql_rows(game)] == [1, 2, 2, 4, 4]


def test_points_behind_the_leader() -> None:
    game = game_with({"A": [2, 2, 2], "B": [2, 0, 0], "C": []})
    assert [(r.name, r.behind_leader) for r in sql.leaderboard(game.id)] == [
        ("A", 0),
        ("B", 4),
        ("C", 6),
    ]


def test_an_empty_game_has_an_empty_leaderboard() -> None:
    assert sql.leaderboard(game_with({}).id) == []
