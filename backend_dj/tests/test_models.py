from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from accounts.models import Host
from common.security import hash_token
from games.models import Answer, Game, Team
from quizzes.models import Question, Quiz, Round

pytestmark = pytest.mark.django_db


def make_host(email: str = "Host@Example.com") -> Host:
    return Host.objects.create_user(email, "correct-horse", display_name="Ведуча")


def make_quiz(host: Host) -> tuple[Quiz, Question]:
    quiz = Quiz.objects.create(host=host, title="Вечір")
    round_ = Round.objects.create(quiz=quiz, position=1, title="Р1")
    question = Question.objects.create(round=round_, position=1, text="?", correct_answer="Франко")
    return quiz, question


def make_game(quiz: Quiz, code: str = "K7MP4Q", status: str = "lobby") -> Game:
    return Game.objects.create(
        quiz=quiz, host=quiz.host, code=code, screen_token_hash=hash_token("s"), status=status
    )


def test_host_email_is_lower_cased_and_password_is_plain_bcrypt() -> None:
    host = make_host()
    assert host.email == "host@example.com"
    assert host.password.startswith("$2b$")
    assert host.check_password("correct-horse")
    assert not host.check_password("wrong")
    assert not host.check_password(None)
    assert not host.check_password("x" * 73)


def test_superuser_and_unusable_password() -> None:
    admin = Host.objects.create_superuser("root@example.com", None)
    assert admin.is_superuser and admin.display_name == "Admin"
    assert not admin.has_usable_password()
    assert not admin.check_password("")


def test_host_permissions_cover_only_the_quiz_editor() -> None:
    host = make_host()
    assert host.has_perm("quizzes.change_quiz") and host.has_module_perms("quizzes")
    assert not host.has_perm("games.change_game") and not host.has_module_perms("games")
    host.is_active = False
    assert not host.has_perm("quizzes.change_quiz")
    assert str(host) == "Ведуча <host@example.com>"


def test_defaults_match_the_old_schema() -> None:
    quiz, question = make_quiz(make_host())
    game = make_game(quiz)
    quiz.refresh_from_db()
    game.refresh_from_db()
    assert (quiz.default_answer_time_sec, quiz.similarity_threshold) == (60, 85)
    assert (question.points, question.accepted_variants, question.answer_time_sec) == (1, [], None)
    assert (game.status, game.phase, game.state_version, game.question_index) == (
        "lobby",
        "lobby",
        0,
        -1,
    )
    assert (game.groups, game.leaderboard, game.last_shown_scores) == ([], [], {})
    assert quiz.updated_at - quiz.created_at < timedelta(seconds=1)
    assert [str(quiz), str(question.round), str(question), str(game)] == [
        "Вечір",
        "1. Р1",
        "?",
        "K7MP4Q (lobby)",
    ]


@pytest.mark.parametrize(
    ("model", "field", "value"),
    [
        ("quiz", "similarity_threshold", 49),
        ("quiz", "default_answer_time_sec", 601),
        ("question", "points", 11),
        ("question", "answer_time_sec", 4),
    ],
)
def test_check_constraints(model: str, field: str, value: int) -> None:
    quiz, question = make_quiz(make_host())
    obj = quiz if model == "quiz" else question
    setattr(obj, field, value)
    with pytest.raises(IntegrityError), transaction.atomic():
        obj.save()


def test_game_code_is_unique_only_among_unfinished_games() -> None:
    quiz, _ = make_quiz(make_host())
    make_game(quiz, status="finished")
    make_game(quiz, status="finished")  # finished games may share a code
    make_game(quiz)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_game(quiz)


def test_team_name_key_and_token_are_unique_per_game() -> None:
    quiz, _ = make_quiz(make_host())
    game = make_game(quiz)
    Team.objects.create(game=game, name="Котики", name_key="котики", token_hash="a")
    with pytest.raises(IntegrityError), transaction.atomic():
        Team.objects.create(game=game, name="Kотики", name_key="котики", token_hash="b")
    with pytest.raises(IntegrityError), transaction.atomic():
        Team.objects.create(game=game, name="Сови", name_key="сови", token_hash="a")
    assert str(Team.objects.get()) == "Котики"


def test_one_answer_per_team_and_question_and_protected_parents() -> None:
    quiz, question = make_quiz(make_host())
    game = make_game(quiz)
    team = Team.objects.create(game=game, name="Котики", name_key="котики", token_hash="a")
    answer = Answer.objects.create(
        game=game, question=question, team=team, raw_text="Франко", normalized_text="франко"
    )
    assert str(answer) == "Франко" and answer.points_awarded == 0 and answer.is_correct is None
    with pytest.raises(IntegrityError), transaction.atomic():
        Answer.objects.create(
            game=game, question=question, team=team, raw_text="x", normalized_text="x"
        )
    with pytest.raises(ProtectedError):
        question.delete()
    with pytest.raises(ProtectedError):
        quiz.delete()
    game.delete()  # cascades to teams and answers
    assert not Team.objects.exists() and not Answer.objects.exists()
