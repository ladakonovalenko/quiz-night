"""Every API error has one shape: {"error": {"code", "message"}} (422 adds "fields")."""

from httpx import AsyncClient

from tests.factories import create_game


async def test_validation_error_uses_our_format(client: AsyncClient) -> None:
    response = await client.post("/auth/register", json={"email": "not-an-email"})

    assert response.status_code == 422
    body = response.json()
    assert "detail" not in body
    error = body["error"]
    assert error["code"] == "validation_error"
    fields = {f["field"] for f in error["fields"]}
    assert {"email", "password", "display_name"} <= fields  # all problems at once
    assert error["message"].startswith(error["fields"][0]["field"] + ": ")


async def test_validation_error_never_echoes_the_password(client: AsyncClient) -> None:
    secret = "my-secret-password-123"
    response = await client.post(
        "/auth/register", json={"email": "x", "password": secret, "display_name": ""}
    )
    assert response.status_code == 422
    assert secret not in response.text


async def test_validation_error_names_the_field_without_its_location(
    client: AsyncClient, host_headers: dict
) -> None:
    game = await create_game(client, host_headers)
    response = await client.post(f"/join/{game['code']}", json={"name": "\u200b"})

    error = response.json()["error"]
    assert error["fields"][0]["field"] == "name"  # not "body.name"
    assert "invisible characters (U+200B)" in error["message"]


async def test_wrong_type_in_the_path_is_a_validation_error(
    client: AsyncClient, host_headers: dict
) -> None:
    response = await client.get("/quizzes/not-a-number", headers=host_headers)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "quiz_id"
