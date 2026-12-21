"""Passwords (bcrypt), host JWTs and random tokens for teams/screens."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.config import Settings

# bcrypt only looks at the first 72 bytes; bcrypt>=5 raises on longer input.
BCRYPT_MAX_BYTES = 72
TOKEN_TYPE_HOST = "host"


# ---------- passwords ----------


def hash_password(password: str, rounds: int) -> str:
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode("utf-8")
    if len(encoded) > BCRYPT_MAX_BYTES:
        return False
    return bcrypt.checkpw(encoded, password_hash.encode("ascii"))


# ---------- host JWT ----------


class InvalidTokenError(Exception):
    """Raised for any bad host token: expired, tampered, wrong type."""


def create_access_token(host_id: int, settings: Settings, now: datetime | None = None) -> str:
    issued_at = now or datetime.now(UTC)
    payload = {
        "sub": str(host_id),
        "type": TOKEN_TYPE_HOST,
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=settings.jwt_expires_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> int:
    """Returns the host id or raises InvalidTokenError."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            # Explicit list: never let the token choose its own algorithm.
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as error:
        raise InvalidTokenError(str(error)) from error

    if payload["type"] != TOKEN_TYPE_HOST:
        raise InvalidTokenError("wrong token type")
    try:
        return int(payload["sub"])
    except ValueError as error:
        raise InvalidTokenError("bad subject") from error


# ---------- team / screen tokens ----------


def generate_token() -> str:
    """32 random bytes, URL-safe. Shown to the client once, never stored."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # sha256 (not bcrypt) is fine here: the token is random, not a human password,
    # and we need a fast, deterministic hash to look the token up.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(token: str, expected_hash: str) -> bool:
    # Constant-time comparison: no timing hints about how many chars matched.
    return secrets.compare_digest(hash_token(token), expected_hash)
