"""Host registration and login."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import conflict, unauthorized
from app.models import Host
from app.schemas.auth import LoginRequest, RegisterRequest
from app.security import create_access_token, hash_password, verify_password

# Hash of a random string. Used when the email is unknown, so a failed login
# takes the same time whether or not the account exists.
_dummy_hash_cache: dict[int, str] = {}


def _dummy_hash(rounds: int) -> str:
    if rounds not in _dummy_hash_cache:
        _dummy_hash_cache[rounds] = hash_password("timing-equalizer", rounds)
    return _dummy_hash_cache[rounds]


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def register_host(
    session: AsyncSession, data: RegisterRequest, settings: Settings
) -> tuple[Host, str]:
    email = normalize_email(data.email)

    existing = await session.scalar(select(Host.id).where(Host.email == email))
    if existing is not None:
        raise conflict("email_taken", "An account with this email already exists")

    host = Host(
        email=email,
        password_hash=hash_password(data.password, settings.bcrypt_rounds),
        display_name=data.display_name,
    )
    session.add(host)
    try:
        await session.commit()
    except IntegrityError as error:
        # Two registrations with the same email at the same moment: the DB index decides.
        await session.rollback()
        raise conflict("email_taken", "An account with this email already exists") from error

    await session.refresh(host)
    return host, create_access_token(host.id, settings)


async def login_host(
    session: AsyncSession, data: LoginRequest, settings: Settings
) -> tuple[Host, str]:
    host = await session.scalar(select(Host).where(Host.email == normalize_email(data.email)))

    password_hash = host.password_hash if host else _dummy_hash(settings.bcrypt_rounds)
    password_ok = verify_password(data.password, password_hash)

    if host is None or not password_ok:
        # Same message for "no such email" and "wrong password".
        raise unauthorized("invalid_credentials", "Email or password is incorrect")

    return host, create_access_token(host.id, settings)
