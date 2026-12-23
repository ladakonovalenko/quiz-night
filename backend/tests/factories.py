"""Small helpers that create test data through the public API."""

from typing import Any

from httpx import AsyncClient

DEFAULT_PASSWORD = "correct-horse-battery"


async def register_host(
    client: AsyncClient, email: str, password: str = DEFAULT_PASSWORD
) -> dict[str, str]:
    response = await client.post(
        "/auth/register",
        json={"email": email, "password": password, "display_name": "Ведучий"},
    )
    assert response.status_code == 201, response.text
    # The browser gets the token as a cookie (S-08). Tests act like a program: take it
    # as a Bearer header and drop the cookies, so the next request is anonymous again.
    token = client.cookies["qn_access"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


async def create_quiz(
    client: AsyncClient, headers: dict[str, str], title: str = "Ерудит-вечір", **fields: Any
) -> dict[str, Any]:
    response = await client.post("/quizzes", json={"title": title, **fields}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def add_round(
    client: AsyncClient, headers: dict[str, str], quiz_id: int, title: str = "Раунд"
) -> dict[str, Any]:
    response = await client.post(
        f"/quizzes/{quiz_id}/rounds", json={"title": title}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def add_question(
    client: AsyncClient, headers: dict[str, str], round_id: int, **fields: Any
) -> dict[str, Any]:
    body = {"text": "Хто написав «Каменярів»?", "correct_answer": "Іван Франко", **fields}
    response = await client.post(f"/rounds/{round_id}/questions", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def create_ready_quiz(client: AsyncClient, headers: dict[str, str]) -> dict[str, Any]:
    """A quiz with one round and one question: enough to start a game."""
    quiz = await create_quiz(client, headers)
    round_ = await add_round(client, headers, quiz["id"])
    await add_question(client, headers, round_["id"])
    return quiz


async def create_game(
    client: AsyncClient, headers: dict[str, str], quiz_id: int | None = None
) -> dict[str, Any]:
    if quiz_id is None:
        quiz_id = (await create_ready_quiz(client, headers))["id"]
    response = await client.post("/games", json={"quiz_id": quiz_id}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def join(client: AsyncClient, code: str, name: str) -> Any:
    return await client.post(f"/join/{code}", json={"name": name})


def error_code(response: Any) -> str:
    return response.json()["error"]["code"]
