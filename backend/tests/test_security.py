"""Password hashing, host JWTs (simplejwt) and random tokens."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from rest_framework_simplejwt.exceptions import TokenError

from accounts.tokens import HostAccessToken
from common.security import (
    generate_token,
    hash_password,
    hash_token,
    is_password_hash,
    tokens_match,
    verify_password,
)
from tests.conftest import TEST_JWT_SECRET, make_token


def test_password_hash_is_not_the_password_and_verifies() -> None:
    hashed = hash_password("пароль-для-квізу", rounds=4)
    assert hashed != "пароль-для-квізу"
    assert hashed.startswith("$2b$04$")
    assert verify_password("пароль-для-квізу", hashed)
    assert not verify_password("інший-пароль", hashed)


def test_same_password_gets_different_hashes_because_of_salt() -> None:
    assert hash_password("same-password", rounds=4) != hash_password("same-password", rounds=4)


def test_verify_rejects_password_longer_than_bcrypt_limit_and_foreign_hashes() -> None:
    hashed = hash_password("a" * 72, rounds=4)
    # bcrypt would ignore byte 73+; we refuse instead of silently truncating.
    assert not verify_password("a" * 73, hashed)
    assert not verify_password("anything", "!unusable-password")


def test_access_token_claims() -> None:
    claims = jwt.decode(make_token(42), TEST_JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "42" and claims["type"] == "host"
    # jti since S-07: the blacklist identifies (refresh) tokens by it.
    assert set(claims) == {"sub", "type", "iat", "exp", "jti"}
    assert HostAccessToken(make_token(42))["sub"] == "42"


def test_expired_token_is_rejected() -> None:
    with pytest.raises(TokenError):
        HostAccessToken(make_token(42, lifetime_minutes=-1))


def test_token_signed_with_another_secret_is_rejected() -> None:
    payload = {"sub": "42", "type": "host", "exp": datetime.now(UTC) + timedelta(minutes=5)}
    token = jwt.encode(payload, "a-completely-different-secret-value", algorithm="HS256")
    with pytest.raises(TokenError):
        HostAccessToken(token)


def test_token_with_wrong_type_is_rejected() -> None:
    with pytest.raises(TokenError):
        HostAccessToken(make_token(42, token_type="team"))


def test_unsigned_token_is_rejected() -> None:
    # The classic "alg: none" attack: a token with no signature at all.
    payload = {"sub": "42", "type": "host", "exp": datetime.now(UTC) + timedelta(minutes=5)}
    token = jwt.encode(payload, key=None, algorithm="none")
    with pytest.raises(TokenError):
        HostAccessToken(token)


def test_random_tokens_are_unique_and_long() -> None:
    tokens = {generate_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(token) >= 43 for token in tokens)  # 32 bytes in base64url


def test_token_hash_matches_only_its_token() -> None:
    token = generate_token()
    stored = hash_token(token)
    assert len(stored) == 64
    assert tokens_match(token, stored)
    assert not tokens_match(generate_token(), stored)


def test_a_token_from_the_fastapi_version_is_no_longer_accepted() -> None:
    """The old server signed {"sub", "type", "iat", "exp"} without "jti", valid 12 h, and
    the browser kept it in localStorage. Since S-07/S-08 tokens carry a jti and live in
    httpOnly cookies: after the switch a host signs in once more (DECISIONS D-63)."""
    now = datetime.now(UTC)
    payload = {"sub": "42", "type": "host", "iat": now, "exp": now + timedelta(minutes=5)}
    old = jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        HostAccessToken(old)


def test_is_password_hash_knows_bcrypt_and_nothing_else() -> None:
    assert is_password_hash(hash_password("secret-pass", 4))
    for value in ["", "plain-text", "!unusable", "pbkdf2_sha256$1$salt$hash", "$2b$04$short"]:
        assert not is_password_hash(value), value
