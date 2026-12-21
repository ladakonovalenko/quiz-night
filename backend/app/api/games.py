"""Games: host endpoints (token required) and public endpoints (room code only)."""

from fastapi import APIRouter, Depends, Request, status

from app.api.rate_limits import limit_by_ip
from app.deps import CurrentHost, DbSession
from app.schemas.game import (
    GameCreate,
    GameCreated,
    GameOut,
    GamePublicInfo,
    ScreenTokenOut,
    TeamJoinRequest,
    TeamJoinResponse,
    TeamOut,
)
from app.services import game_service

router = APIRouter(tags=["games"])


# ---------- host ----------


@router.post("/games", response_model=GameCreated, status_code=status.HTTP_201_CREATED)
async def create_game(data: GameCreate, host: CurrentHost, session: DbSession):
    game, screen_token = await game_service.create_game(session, host, data)
    return GameCreated(**GameOut.model_validate(game).model_dump(), screen_token=screen_token)


@router.get("/games", response_model=list[GameOut])
async def list_games(host: CurrentHost, session: DbSession):
    return await game_service.list_games(session, host)


@router.get("/games/{game_id}", response_model=GameOut)
async def get_game(game_id: int, host: CurrentHost, session: DbSession):
    return await game_service.get_owned_game(session, host, game_id)


@router.post("/games/{game_id}/screen-token", response_model=ScreenTokenOut)
async def rotate_screen_token(game_id: int, host: CurrentHost, session: DbSession):
    token = await game_service.rotate_screen_token(session, host, game_id)
    return ScreenTokenOut(screen_token=token)


@router.get("/games/{game_id}/teams", response_model=list[TeamOut])
async def list_teams(game_id: int, host: CurrentHost, session: DbSession):
    return await game_service.list_teams(session, host, game_id)


# ---------- public (teams) ----------


@router.get(
    "/join/{code}",
    response_model=GamePublicInfo,
    dependencies=[Depends(limit_by_ip("lookup"))],
)
async def get_game_info(code: str, session: DbSession):
    game = await game_service.get_active_game_by_code(session, code)
    return GamePublicInfo(
        code=game.code,
        status=game.status,
        venue_name=game.venue_name,
        quiz_title=await game_service.get_quiz_title(session, game.quiz_id),
    )


@router.post(
    "/join/{code}",
    response_model=TeamJoinResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip("join"))],
)
async def join_game(code: str, data: TeamJoinRequest, session: DbSession, request: Request):
    team, game, team_token = await game_service.join_game(session, code, data.name)
    # The team row is committed; now tell the live game (host lobby, screen).
    await request.app.state.hub.notify_team_joined(game.id, team.id, team.name)
    return TeamJoinResponse(
        team_id=team.id,
        game_id=game.id,
        game_code=game.code,
        name=team.name,
        team_token=team_token,
    )
