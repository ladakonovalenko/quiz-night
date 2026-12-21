from fastapi import APIRouter, Depends, status

from app.api.rate_limits import limit_by_ip
from app.deps import CurrentHost, DbSession, SettingsDep
from app.schemas.auth import HostOut, LoginRequest, RegisterRequest, TokenResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip("auth"))],
)
async def register(data: RegisterRequest, session: DbSession, settings: SettingsDep):
    host, token = await auth_service.register_host(session, data, settings)
    return TokenResponse(access_token=token, host=HostOut.model_validate(host))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_by_ip("auth"))])
async def login(data: LoginRequest, session: DbSession, settings: SettingsDep):
    host, token = await auth_service.login_host(session, data, settings)
    return TokenResponse(access_token=token, host=HostOut.model_validate(host))


@router.get("/me", response_model=HostOut)
async def me(host: CurrentHost):
    return host
