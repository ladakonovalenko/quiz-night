import pytest
from django.test import Client

from accounts.models import Host
from quizzes.models import Question, Quiz, Round

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse"


@pytest.fixture
def owner() -> Host:
    return Host.objects.create_user("owner@example.com", PASSWORD, display_name="Owner")


@pytest.fixture
def stranger_quiz() -> Quiz:
    stranger = Host.objects.create_user("x@example.com", PASSWORD, display_name="X")
    quiz = Quiz.objects.create(host=stranger, title="Чужий квіз")
    round_ = Round.objects.create(quiz=quiz, position=1, title="Чужий раунд")
    Question.objects.create(round=round_, position=1, text="Чуже питання", correct_answer="a")
    return quiz


def login(host: Host) -> Client:
    client = Client()
    assert client.login(email=host.email, password=PASSWORD)
    return client


def test_host_sees_only_own_quizzes(owner: Host, stranger_quiz: Quiz) -> None:
    Quiz.objects.create(host=owner, title="Мій квіз")
    client = login(owner)
    page = client.get("/admin/quizzes/quiz/").content.decode()
    assert "Мій квіз" in page and "Чужий квіз" not in page
    assert client.get(f"/admin/quizzes/quiz/{stranger_quiz.id}/change/").status_code == 302
    rounds = client.get("/admin/quizzes/round/").content.decode()
    questions = client.get("/admin/quizzes/question/").content.decode()
    assert "Чужий раунд" not in rounds and "Чуже питання" not in questions


def test_host_cannot_open_other_admin_sections(owner: Host) -> None:
    client = login(owner)
    assert client.get("/admin/games/game/").status_code == 403
    assert client.get("/admin/accounts/host/").status_code == 403


def test_quiz_created_in_admin_belongs_to_the_signed_in_host(owner: Host) -> None:
    client = login(owner)
    response = client.post(
        "/admin/quizzes/quiz/add/",
        {
            "title": "Новий",
            "default_answer_time_sec": 60,
            "similarity_threshold": 85,
            "rounds-TOTAL_FORMS": 1,
            "rounds-INITIAL_FORMS": 0,
            "rounds-0-position": 1,
            "rounds-0-title": "Перший",
        },
    )
    assert response.status_code == 302, response.content.decode()[:500]
    quiz = Quiz.objects.get(title="Новий")
    assert quiz.host == owner and quiz.rounds.get().title == "Перший"


def test_round_page_edits_questions_inline_and_only_offers_own_quizzes(
    owner: Host, stranger_quiz: Quiz
) -> None:
    quiz = Quiz.objects.create(host=owner, title="Мій")
    round_ = Round.objects.create(quiz=quiz, position=1, title="Р1")
    client = login(owner)
    page = client.get(f"/admin/quizzes/round/{round_.id}/change/").content.decode()
    assert "Мій" in page and "Чужий квіз" not in page
    question_page = client.get("/admin/quizzes/question/add/").content.decode()
    assert "Р1" in question_page and "Чужий раунд" not in question_page


def test_superuser_sees_everything(owner: Host, stranger_quiz: Quiz) -> None:
    Host.objects.create_superuser("root@example.com", PASSWORD)
    client = Client()
    assert client.login(email="root@example.com", password=PASSWORD)
    assert "Чужий квіз" in client.get("/admin/quizzes/quiz/").content.decode()
    for url in ["/admin/games/game/", "/admin/games/answer/", "/admin/accounts/host/"]:
        assert client.get(url).status_code == 200
    assert "Чужий квіз" in client.get("/admin/quizzes/round/add/").content.decode()
