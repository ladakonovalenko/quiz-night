"""Reusable FastAPI dependencies."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import unauthorized
from app.models import Host
from app.security import InvalidTokenError, decode_access_token


def get_app_settings(request: Request) -> Settings:
    # Read settings from the app instance, so an app built by tests
    # with custom settings uses exactly those settings.
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    # One session per request; closed automatically when the request ends.
    async with request.app.state.sessionmaker() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]

# auto_error=False: we raise our own 401 in the common error format.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_host(
    session: DbSession,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Host:
    if credentials is None:
        raise unauthorized("not_authenticated", "Authorization header is missing")

    try:
        host_id = decode_access_token(credentials.credentials, settings)
    except InvalidTokenError as error:
        raise unauthorized("invalid_token", "Token is invalid or expired") from error

    host = await session.get(Host, host_id)
    if host is None:
        # Valid signature, but the account no longer exists.
        raise unauthorized("invalid_token", "Token is invalid or expired")
    return host


CurrentHost = Annotated[Host, Depends(get_current_host)]
