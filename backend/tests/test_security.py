"""Unit tests for password hashing, JWTs and random tokens (no database)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import Settings
from app.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    generate_token,
    hash_password,
    hash_token,
    tokens_match,
    verify_password,
)

SETTINGS = Settings(_env_file=None, jwt_secret="unit-test-secret-unit-test-secret")


def test_password_hash_is_not_the_password_and_verifies() -> None:
    hashed = hash_password("пароль-для-квізу", rounds=4)

    assert hashed != "пароль-для-квізу"
    assert hashed.startswith("$2b$04$")
    assert verify_password("пароль-для-квізу", hashed)
    assert not verify_password("інший-пароль", hashed)


def test_same_password_gets_different_hashes_because_of_salt() -> None:
    assert hash_password("same-password", rounds=4) != hash_password("same-password", rounds=4)


def test_verify_rejects_password_longer_than_bcrypt_limit() -> None:
    hashed = hash_password("a" * 72, rounds=4)

    # bcrypt would ignore byte 73+; we refuse instead of silently truncating.
    assert not verify_password("a" * 73, hashed)


def test_access_token_round_trip() -> None:
    token = create_access_token(42, SETTINGS)

    assert decode_access_token(token, SETTINGS) == 42


def test_expired_token_is_rejected() -> None:
    long_ago = datetime.now(UTC) - timedelta(minutes=SETTINGS.jwt_expires_minutes + 1)
    token = create_access_token(42, SETTINGS, now=long_ago)

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SETTINGS)


def test_token_signed_with_another_secret_is_rejected() -> None:
    other = Settings(_env_file=None, jwt_secret="a-completely-different-secret-value")
    token = create_access_token(42, other)

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SETTINGS)


def test_token_with_wrong_type_is_rejected() -> None:
    payload = {
        "sub": "42",
        "type": "team",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    token = jwt.encode(payload, SETTINGS.jwt_secret, algorithm="HS256")

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SETTINGS)


def test_unsigned_token_is_rejected() -> None:
    # The classic "alg: none" attack: a token with no signature at all.
    payload = {"sub": "42", "type": "host", "exp": datetime.now(UTC) + timedelta(minutes=5)}
    token = jwt.encode(payload, key=None, algorithm="none")

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SETTINGS)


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
