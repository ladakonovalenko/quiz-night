"""A host can never read or change another host's quizzes, rounds, questions or games.

Foreign items answer 404 (not 403), so ids of other hosts' data cannot be probed.
"""

import pytest
from httpx import AsyncClient

from tests.factories import add_question, add_round, create_game, create_quiz


@pytest.fixture
async def owner_data(client: AsyncClient, host_headers: dict) -> dict:
    quiz = await create_quiz(client, host_headers, title="Мій квіз")
    round_ = await add_round(client, host_headers, quiz["id"], "Мій раунд")
    question = await add_question(client, host_headers, round_["id"], text="Моє питання")
    game = await create_game(client, host_headers, quiz["id"])
    return {"quiz": quiz, "round": round_, "question": question, "game": game}


def stranger_requests(data: dict) -> list[tuple[str, str, dict | None]]:
    quiz_id = data["quiz"]["id"]
    round_id = data["round"]["id"]
    question_id = data["question"]["id"]
    game_id = data["game"]["id"]
    return [
        ("GET", f"/quizzes/{quiz_id}", None),
        ("PATCH", f"/quizzes/{quiz_id}", {"title": "Зламано"}),
        ("DELETE", f"/quizzes/{quiz_id}", None),
        ("POST", f"/quizzes/{quiz_id}/rounds", {"title": "Чужий раунд"}),
        ("PUT", f"/quizzes/{quiz_id}/rounds/order", {"ids": [round_id]}),
        ("PATCH", f"/rounds/{round_id}", {"title": "Зламано"}),
        ("DELETE", f"/rounds/{round_id}", None),
        ("POST", f"/rounds/{round_id}/questions", {"text": "?", "correct_answer": "!"}),
        ("PUT", f"/rounds/{round_id}/questions/order", {"ids": [question_id]}),
        ("PATCH", f"/questions/{question_id}", {"text": "Зламано"}),
        ("DELETE", f"/questions/{question_id}", None),
        ("GET", f"/games/{game_id}", None),
        ("POST", f"/games/{game_id}/screen-token", None),
        ("GET", f"/games/{game_id}/teams", None),
        ("POST", "/games", {"quiz_id": quiz_id}),
    ]


async def test_stranger_gets_404_everywhere_and_nothing_changes(
    client: AsyncClient, host_headers: dict, other_host_headers: dict, owner_data: dict
) -> None:
    before = (await client.get(f"/quizzes/{owner_data['quiz']['id']}", headers=host_headers)).json()

    for method, url, body in stranger_requests(owner_data):
        response = await client.request(method, url, json=body, headers=other_host_headers)
        assert response.status_code == 404, f"{method} {url} -> {response.status_code}"

    after = (await client.get(f"/quizzes/{owner_data['quiz']['id']}", headers=host_headers)).json()
    # Title, rounds and questions are exactly as the owner left them.
    assert after == before


async def test_strangers_lists_do_not_include_my_data(
    client: AsyncClient, other_host_headers: dict, owner_data: dict
) -> None:
    quizzes = await client.get("/quizzes", headers=other_host_headers)
    games = await client.get("/games", headers=other_host_headers)

    assert quizzes.json() == []
    assert games.json() == []
