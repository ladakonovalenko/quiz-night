import pytest
from httpx import AsyncClient

from accounts.models import Host
from tests.conftest import make_token, orm
from tests.factories import DEFAULT_PASSWORD, error_code, register_host


async def test_register_returns_the_host_and_sets_cookies(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "Lada@Example.com", "password": DEFAULT_PASSWORD, "display_name": " Лада "},
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"host"}  # the tokens are httpOnly cookies now (S-08)
    assert response.cookies.get("qn_access")
    assert body["host"]["email"] == "lada@example.com"  # stored lower-cased
    assert body["host"]["display_name"] == "Лада"


async def test_password_is_stored_as_bcrypt_hash(client: AsyncClient) -> None:
    await register_host(client, "hash@example.com")

    stored = await orm(lambda: Host.objects.values_list("password", flat=True).first())

    assert stored is not None
    assert stored != DEFAULT_PASSWORD
    assert stored.startswith("$2b$")


async def test_register_duplicate_email_case_insensitive(client: AsyncClient) -> None:
    await register_host(client, "same@example.com")

    response = await client.post(
        "/auth/register",
        json={"email": "SAME@example.com", "password": DEFAULT_PASSWORD, "display_name": "X"},
    )

    assert response.status_code == 409
    assert error_code(response) == "email_taken"


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "a@example.com", "password": "short", "display_name": "X"},
    )

    assert response.status_code == 422


async def test_register_rejects_password_over_72_bytes(client: AsyncClient) -> None:
    # 37 Cyrillic letters = 74 bytes in UTF-8, although only 37 characters.
    response = await client.post(
        "/auth/register",
        json={"email": "a@example.com", "password": "я" * 37, "display_name": "X"},
    )

    assert response.status_code == 422


async def test_register_rejects_invalid_email(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "not-an-email", "password": DEFAULT_PASSWORD, "display_name": "X"},
    )

    assert response.status_code == 422


async def test_login_success(client: AsyncClient) -> None:
    await register_host(client, "login@example.com")

    response = await client.post(
        "/auth/login", json={"email": "LOGIN@example.com", "password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["host"]["email"] == "login@example.com"


async def test_login_wrong_password_and_unknown_email_look_the_same(client: AsyncClient) -> None:
    await register_host(client, "login@example.com")

    wrong_password = await client.post(
        "/auth/login", json={"email": "login@example.com", "password": "wrong-password"}
    )
    unknown_email = await client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    # Identical bodies: an attacker cannot tell which emails are registered.
    assert wrong_password.json() == unknown_email.json()
    assert error_code(wrong_password) == "invalid_credentials"


async def test_me_returns_current_host(client: AsyncClient, host_headers: dict) -> None:
    response = await client.get("/auth/me", headers=host_headers)

    assert response.status_code == 200
    assert response.json()["email"] == "owner@example.com"


async def test_me_without_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me")

    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_with_garbage_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"})

    assert response.status_code == 401
    assert error_code(response) == "invalid_token"


async def test_me_with_expired_token(client: AsyncClient, host_headers: dict) -> None:
    token = make_token(1, lifetime_minutes=-60)

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert error_code(response) == "invalid_token"


async def test_me_with_token_of_deleted_host(client: AsyncClient) -> None:
    token = make_token(999_999)

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


@pytest.mark.parametrize("header", ["Basic abc", "Bearer", "Token abc"])
async def test_another_scheme_or_no_token_counts_as_missing(
    client: AsyncClient, header: str
) -> None:
    """Like the FastAPI version (contract check, audit P-04): only "Bearer <token>" is
    a token at all; anything else is a missing header, not an invalid token."""
    response = await client.get("/auth/me", headers={"Authorization": header})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


# ---------- S-10: Django's password validators, with codes the client can translate ----------


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("password", "password_too_common"),  # 8 characters, but on every leaked list
        ("qwerty123", "password_too_common"),
        ("38274619", "password_entirely_numeric"),
        ("short", "password_too_short"),
    ],
)
async def test_register_refuses_weak_passwords_with_a_code(
    client: AsyncClient, password: str, code: str
) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "weak@example.com", "password": password, "display_name": "X"},
    )

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert {"field": "password", "code": code} in [
        {"field": f["field"], "code": f.get("code")} for f in body["fields"]
    ]


async def test_register_refuses_a_password_like_the_email(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={
            "email": "ladakonovalenko@example.com",
            "password": "ladakonovalenko",
            "display_name": "X",
        },
    )

    assert response.status_code == 422
    codes = [f.get("code") for f in response.json()["error"]["fields"]]
    assert "password_too_similar" in codes


async def test_password_errors_are_english_in_the_api(client: AsyncClient) -> None:
    """The API speaks English (D-56); the app translates by code (UA/EN)."""
    response = await client.post(
        "/auth/register",
        json={"email": "weak@example.com", "password": "password", "display_name": "X"},
        headers={"Accept-Language": "uk"},
    )

    messages = [f["message"] for f in response.json()["error"]["fields"]]
    assert any("too common" in m for m in messages), messages


async def test_a_strong_password_still_registers(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={
            "email": "strong@example.com",
            "password": "lviv-quiz-night-2027",  # gitleaks:allow (test data, not a secret)
            "display_name": "X",
        },
    )
    assert response.status_code == 201
