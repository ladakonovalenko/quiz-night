"""The admin sign-in shares the per-IP limit of /auth/login (audit S-01).

Every host can open the admin, with the same password as the API. Without a limit the
admin form was a way around the 10-per-minute limit of /auth/login for guessing passwords.
"""

import re

from starlette.testclient import TestClient


def admin_login(tc: TestClient, password: str) -> int:
    page = tc.get("/admin/login/")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    assert token, "the admin login form has a CSRF token"
    response = tc.post(
        "/admin/login/",
        data={
            "username": "nobody@example.com",
            "password": password,
            "csrfmiddlewaretoken": token.group(1),
        },
        follow_redirects=False,
    )
    return response.status_code


def test_admin_sign_in_attempts_are_limited_per_ip(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_auth_per_minute=3)) as tc:
        statuses = [admin_login(tc, f"wrong-{i}") for i in range(4)]
    assert statuses == [200, 200, 200, 429]


def test_admin_and_api_sign_ins_count_together(make_ws_app) -> None:
    body = {"email": "nobody@example.com", "password": "whatever-password"}
    with TestClient(make_ws_app(rest_auth_per_minute=3)) as tc:
        api = [tc.post("/auth/login", json=body).status_code for _ in range(2)]
        admin = [admin_login(tc, "wrong") for _ in range(2)]
    assert api == [401, 401]
    assert admin == [200, 429]


def test_viewing_the_admin_form_is_not_limited(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_auth_per_minute=1)) as tc:
        assert [tc.get("/admin/login/").status_code for _ in range(5)] == [200] * 5
