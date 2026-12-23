"""S-07 + S-08: short access token, rotating refresh token, httpOnly cookies, CSRF.

The browser never sees a token: sign-in sets
    qn_access   httpOnly, 15 minutes, Path=/              (sent with every API call)
    qn_refresh  httpOnly, 14 days,    Path=/api/auth/     (only to refresh / logout)
    qn_csrf     readable by the page's JS; unsafe requests must echo it in X-CSRF-Token
Programs (scripts, tests) may still send `Authorization: Bearer <access>`.
"""

from http.cookies import SimpleCookie

import jwt
import pytest
from httpx import AsyncClient, Response

from tests.factories import DEFAULT_PASSWORD

PREFIX = "/api"  # the browser reaches the API under /api (same site as the app)


def set_cookies(response: Response) -> dict[str, SimpleCookie]:
    """name -> parsed Set-Cookie of one response."""
    out = {}
    for header in response.headers.get_list("set-cookie"):
        cookie = SimpleCookie()
        cookie.load(header)
        for name in cookie:
            out[name] = cookie
    return out


async def sign_up(client: AsyncClient, email: str = "cookie@example.com") -> Response:
    response = await client.post(
        f"{PREFIX}/auth/register",
        json={"email": email, "password": DEFAULT_PASSWORD, "display_name": "Лада"},
    )
    assert response.status_code == 201, response.text
    return response


def csrf(client: AsyncClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["qn_csrf"]}


# ---------- sign-in sets cookies, the body has no token ----------


async def test_register_sets_httponly_cookies_and_returns_no_token(client: AsyncClient) -> None:
    response = await sign_up(client)

    cookies = set_cookies(response)
    access, refresh, token = (
        cookies["qn_access"]["qn_access"],
        cookies["qn_refresh"]["qn_refresh"],
        cookies["qn_csrf"]["qn_csrf"],
    )
    assert access["httponly"] and refresh["httponly"]
    assert not token["httponly"]  # the page must read it
    assert access["samesite"] == refresh["samesite"] == "Lax"
    assert access["path"] == "/"
    assert refresh["path"] == "/api/auth/"
    assert int(access["max-age"]) == 15 * 60
    assert int(refresh["max-age"]) == 14 * 24 * 3600

    body = response.json()
    assert "access_token" not in body and "refresh" not in body
    assert body["host"]["email"] == "cookie@example.com"


async def test_login_sets_the_same_cookies(client: AsyncClient) -> None:
    await sign_up(client)
    client.cookies.clear()

    response = await client.post(
        f"{PREFIX}/auth/login", json={"email": "cookie@example.com", "password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 200
    assert {"qn_access", "qn_refresh", "qn_csrf"} <= set(set_cookies(response))


async def test_the_access_token_lives_15_minutes(client: AsyncClient) -> None:
    await sign_up(client)
    claims = jwt.decode(client.cookies["qn_access"], options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 15 * 60
    assert claims["type"] == "host"


# ---------- the cookie authenticates; unsafe requests need the CSRF echo ----------


async def test_the_cookie_alone_authenticates_a_read(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.get(f"{PREFIX}/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "cookie@example.com"


async def test_api_paths_work_with_and_without_the_prefix(client: AsyncClient) -> None:
    await sign_up(client)
    assert (await client.get("/auth/me")).status_code == 200
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 200


async def test_a_cookie_write_without_the_csrf_header_is_refused(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.post(f"{PREFIX}/quizzes", json={"title": "Чужий сайт"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


async def test_a_cookie_write_with_a_wrong_csrf_header_is_refused(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.post(
        f"{PREFIX}/quizzes", json={"title": "x"}, headers={"X-CSRF-Token": "guess"}
    )

    assert response.status_code == 403


async def test_a_cookie_write_with_the_csrf_header_works(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.post(f"{PREFIX}/quizzes", json={"title": "Свій"}, headers=csrf(client))

    assert response.status_code == 201


async def test_a_bearer_header_needs_no_csrf(client: AsyncClient) -> None:
    """Programs send the token themselves; a foreign page cannot make the browser do that."""
    await sign_up(client)
    token = client.cookies["qn_access"]
    client.cookies.clear()

    response = await client.post(
        "/quizzes", json={"title": "Скрипт"}, headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201


# ---------- refresh: rotation and revocation ----------


async def test_refresh_gives_new_cookies_and_revokes_the_old_refresh(client: AsyncClient) -> None:
    await sign_up(client)
    old_refresh = client.cookies["qn_refresh"]

    response = await client.post(f"{PREFIX}/auth/refresh", headers=csrf(client))

    assert response.status_code == 200
    assert response.json()["host"]["email"] == "cookie@example.com"
    assert {"qn_access", "qn_refresh"} <= set(set_cookies(response))
    assert client.cookies["qn_refresh"] != old_refresh

    # The old refresh token was rotated out: using it again fails (stolen copy is useless).
    client.cookies.set("qn_refresh", old_refresh, path="/api/auth/")
    replay = await client.post(f"{PREFIX}/auth/refresh", headers=csrf(client))
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_token"


async def test_refresh_needs_the_csrf_header(client: AsyncClient) -> None:
    await sign_up(client)
    assert (await client.post(f"{PREFIX}/auth/refresh")).status_code == 403


async def test_refresh_without_a_cookie_is_401(client: AsyncClient) -> None:
    response = await client.post(f"{PREFIX}/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_a_deactivated_host_cannot_refresh(client: AsyncClient) -> None:
    from accounts.models import Host
    from tests.conftest import orm

    await sign_up(client)
    await orm(lambda: Host.objects.filter(email="cookie@example.com").update(is_active=False))

    response = await client.post(f"{PREFIX}/auth/refresh", headers=csrf(client))

    assert response.status_code == 401


# ---------- logout ----------


async def test_logout_clears_the_cookies_and_revokes_the_refresh(client: AsyncClient) -> None:
    await sign_up(client)
    refresh = client.cookies["qn_refresh"]
    headers = csrf(client)

    response = await client.post(f"{PREFIX}/auth/logout", headers=headers)

    assert response.status_code == 204
    cleared = set_cookies(response)
    for name in ("qn_access", "qn_refresh", "qn_csrf"):
        assert int(cleared[name][name]["max-age"]) == 0
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401

    client.cookies.set("qn_refresh", refresh, path="/api/auth/")
    client.cookies.set("qn_csrf", headers["X-CSRF-Token"])
    again = await client.post(f"{PREFIX}/auth/refresh", headers=headers)
    assert again.status_code == 401  # the refresh token was revoked, not just forgotten


async def test_logout_without_being_signed_in_is_fine(client: AsyncClient) -> None:
    assert (await client.post(f"{PREFIX}/auth/logout")).status_code == 204


# ---------- WebSocket tickets ----------


async def test_a_ws_ticket_is_short_and_bound_to_one_game(client: AsyncClient) -> None:
    from tests.factories import create_game

    await sign_up(client)
    game = await create_game(client, csrf(client))

    response = await client.post(
        f"{PREFIX}/auth/ws-ticket", json={"game_code": game["code"]}, headers=csrf(client)
    )

    assert response.status_code == 201
    body = response.json()
    assert len(body["ticket"]) >= 32
    assert body["expires_in"] == 30


async def test_no_ticket_for_someone_elses_game(client: AsyncClient) -> None:
    from tests.factories import create_game

    await sign_up(client, "owner@example.com")
    game = await create_game(client, csrf(client))
    client.cookies.clear()
    await sign_up(client, "other@example.com")

    response = await client.post(
        f"{PREFIX}/auth/ws-ticket", json={"game_code": game["code"]}, headers=csrf(client)
    )

    assert response.status_code == 404


async def test_a_ticket_needs_a_signed_in_host(client: AsyncClient) -> None:
    response = await client.post(f"{PREFIX}/auth/ws-ticket", json={"game_code": "ABCDEF"})
    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/auth/refresh", "/auth/logout", "/auth/ws-ticket"])
async def test_new_routes_are_in_the_api_schema(client: AsyncClient, path: str) -> None:
    schema = (await client.get("/api/schema", headers={"Accept": "application/json"})).json()
    assert path in schema["paths"]
