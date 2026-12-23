"""Request validation details that the frontend relies on (same rules as pydantic had)."""

import re

import pytest
from django.test import Client
from httpx import AsyncClient

from tests.factories import add_round, create_quiz


def fields(response) -> dict[str, str]:  # type: ignore[no-untyped-def]
    assert response.status_code == 422, response.text
    return {f["field"]: f["message"] for f in response.json()["error"]["fields"]}


async def test_body_must_be_an_object(client: AsyncClient, host_headers: dict) -> None:
    response = await client.post("/quizzes", json=["not", "an", "object"], headers=host_headers)
    assert fields(response) == {"": "Input should be a valid dictionary"}


async def test_types_are_strict(client: AsyncClient, host_headers: dict) -> None:
    response = await client.post(
        "/quizzes",
        json={"title": 42, "default_answer_time_sec": True, "similarity_threshold": 20},
        headers=host_headers,
    )
    errors = fields(response)
    assert errors["title"] == "Input should be a valid string"
    assert set(errors) == {"title", "default_answer_time_sec", "similarity_threshold"}


async def test_unknown_fields_are_rejected_next_to_other_errors(
    client: AsyncClient, host_headers: dict
) -> None:
    response = await client.post(
        "/quizzes", json={"title": "", "colour": "red"}, headers=host_headers
    )
    errors = fields(response)
    assert errors["colour"] == "Extra inputs are not permitted"
    assert errors["title"].startswith("String should have at least 1")


async def test_length_limits_and_optional_text(client: AsyncClient, host_headers: dict) -> None:
    too_long = await client.post("/quizzes", json={"title": "x" * 121}, headers=host_headers)
    assert "at most 120" in fields(too_long)["title"]
    description = await client.post(
        "/quizzes", json={"title": "T", "description": "d" * 1001}, headers=host_headers
    )
    assert "at most 1000" in fields(description)["description"]
    blank = await client.post(
        "/quizzes", json={"title": "T", "description": "   "}, headers=host_headers
    )
    assert blank.status_code == 201 and blank.json()["description"] is None


async def test_errors_inside_lists_name_the_index(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    response = await client.post(
        f"/rounds/{round_['id']}/questions",
        json={"text": "?", "correct_answer": "a", "accepted_variants": ["ok", "", "x" * 201]},
        headers=host_headers,
    )
    assert set(fields(response)) == {"accepted_variants.1", "accepted_variants.2"}


async def test_patch_may_not_null_a_required_field(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    url = f"/quizzes/{quiz['id']}"
    response = await client.patch(url, json={"title": None}, headers=host_headers)
    assert "title" in fields(response)


async def test_bearer_without_token_and_other_schemes(client: AsyncClient) -> None:
    for header in ("Bearer", "Basic abc"):
        response = await client.get("/auth/me", headers={"Authorization": header})
        assert response.status_code == 401, header
        assert response.headers["www-authenticate"] == "Bearer"


async def test_password_rules(client: AsyncClient) -> None:
    short = await client.post(
        "/auth/register", json={"email": "a@b.co", "password": "short", "display_name": "A"}
    )
    assert "at least 8" in fields(short)["password"]
    not_text = await client.post(
        "/auth/register", json={"email": "a@b.co", "password": 12345678, "display_name": "A"}
    )
    assert "valid string" in fields(not_text)["password"]
    too_many_bytes = await client.post(
        "/auth/register", json={"email": "a@b.co", "password": "ї" * 37, "display_name": "A"}
    )
    assert "72 bytes" in fields(too_many_bytes)["password"]
    assert "short" not in short.text  # submitted values are never echoed


async def test_swagger_ui_and_schema_list_the_old_routes(client: AsyncClient) -> None:
    schema = (await client.get("/api/schema", headers={"Accept": "application/json"})).json()
    for path in ("/auth/login", "/quizzes/{quiz_id}", "/join/{code}", "/games/{game_id}/teams"):
        assert path in schema["paths"], path
    assert (await client.get("/api/docs")).status_code == 200


# ---------- one language for the API (audit P-01) ----------


async def test_api_messages_are_english_like_the_fastapi_version(
    client: AsyncClient, host_headers: dict
) -> None:
    """LANGUAGE_CODE is "uk" for the admin. Django and DRF translate their own messages,
    so part of the API answered in Ukrainian and part in English."""
    responses = [
        await client.post(
            "/quizzes", headers=host_headers, json={"title": "t", "default_answer_time_sec": 4}
        ),
        await client.post(
            "/auth/register",
            json={"email": "nope", "password": "password-123", "display_name": "X"},
        ),
        await client.post("/auth/register", json={"email": "a@example.com"}),
        await client.put("/quizzes", headers=host_headers, json={}),
        await client.post("/games", headers=host_headers, json={"quiz_id": "x"}),
    ]
    messages = [r.json()["error"]["message"] for r in responses]
    assert [r.status_code for r in responses] == [422, 422, 422, 405, 422]
    for message in messages:
        assert not re.search("[А-Яа-яІіЇїЄєҐґ]", message), message
    assert "greater than or equal to 5" in messages[0]


@pytest.mark.django_db
def test_the_admin_stays_ukrainian() -> None:
    assert "Увійти" in Client().get("/admin/login/").content.decode()
