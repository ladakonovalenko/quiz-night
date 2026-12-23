"""Passwords (bcrypt) and random tokens for teams and screens.

Host JWTs are issued by djangorestframework-simplejwt (accounts/tokens.py).
"""

import hashlib
import secrets

import bcrypt

# bcrypt only looks at the first 72 bytes; bcrypt>=5 raises on longer input.
BCRYPT_MAX_BYTES = 72


def hash_password(password: str, rounds: int) -> str:
    """A plain bcrypt hash ("$2b$12$..."), the same format the FastAPI version stored,
    so accounts imported from the old database keep working."""
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode("utf-8")
    if len(encoded) > BCRYPT_MAX_BYTES or not password_hash.startswith("$2"):
        return False
    return bcrypt.checkpw(encoded, password_hash.encode("ascii"))


def is_password_hash(value: str) -> bool:
    """True if `value` is a bcrypt hash verify_password can check (used before an import)."""
    try:
        bcrypt.checkpw(b"", value.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return False
    return True


def generate_token() -> str:
    """32 random bytes, URL-safe. Shown to the client once, never stored."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # sha256 (not bcrypt) is fine here: the token is random, not a human password,
    # and a fast, deterministic hash lets us look the token up.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(token: str, expected_hash: str) -> bool:
    # Constant-time comparison: no timing hints about how many chars matched.
    return secrets.compare_digest(hash_token(token), expected_hash)
