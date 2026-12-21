"""Who is connecting? Exactly one token in the query string decides the role.

?token=<host JWT>          -> host (must own the game)
?team_token=<team token>   -> team of this game
?screen_token=<token>      -> projector screen of this game
"""

from dataclasses import dataclass

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.engine.commands import Actor
from app.models import Game, GameStatus, Team
from app.security import InvalidTokenError, decode_access_token, hash_token, tokens_match
from app.services.game_service import normalize_game_code


class CloseCode:
    """WebSocket close codes. 4000-4999 are free for applications."""

    BAD_REQUEST = 4400  # no token / several tokens / malformed code
    UNAUTHORIZED = 4401  # token invalid or expired
    FORBIDDEN = 4403  # valid host, but not the owner of this game
    NOT_FOUND = 4404  # no game with this code
    GAME_STATE_LOST = 4410  # game in progress, live state lost (see state_loader)
    # Temporary: the client retries with backoff and gets in once a slot is free.
    TOO_MANY_CONNECTIONS = 4409  # this team/screen/host already has its max open connections
    TOO_MANY_HANDSHAKES = 4429  # too many new connections from this IP in the last minute


class WsAuthError(Exception):
    def __init__(self, close_code: int, reason: str) -> None:
        super().__init__(reason)
        self.close_code = close_code
        self.reason = reason


@dataclass(frozen=True)
class WsIdentity:
    game_id: int
    actor: Actor


async def find_game_by_code(session: AsyncSession, raw_code: str) -> Game:
    """The active game with this code; if none, the most recent finished one
    (so a podium screen can be refreshed after the game ends)."""
    code = normalize_game_code(raw_code)
    if code is None:
        raise WsAuthError(CloseCode.NOT_FOUND, "Game not found")
    finished_last = case((Game.status == GameStatus.FINISHED, 1), else_=0)
    game = await session.scalar(
        select(Game).where(Game.code == code).order_by(finished_last, Game.created_at.desc())
    )
    if game is None:
        raise WsAuthError(CloseCode.NOT_FOUND, "Game not found")
    return game


async def authenticate(
    session: AsyncSession,
    settings: Settings,
    code: str,
    query: dict[str, str],
) -> WsIdentity:
    tokens = {
        name: query[name] for name in ("token", "team_token", "screen_token") if query.get(name)
    }
    if len(tokens) != 1:
        raise WsAuthError(
            CloseCode.BAD_REQUEST, "Pass exactly one of: token, team_token, screen_token"
        )

    game = await find_game_by_code(session, code)
    ((name, value),) = tokens.items()

    if name == "token":
        try:
            host_id = decode_access_token(value, settings)
        except InvalidTokenError as error:
            raise WsAuthError(CloseCode.UNAUTHORIZED, "Invalid or expired host token") from error
        if host_id != game.host_id:
            raise WsAuthError(CloseCode.FORBIDDEN, "You are not the host of this game")
        return WsIdentity(game.id, Actor.host(host_id))

    if name == "team_token":
        team_id = await session.scalar(
            select(Team.id).where(Team.game_id == game.id, Team.token_hash == hash_token(value))
        )
        if team_id is None:
            raise WsAuthError(CloseCode.UNAUTHORIZED, "Invalid team token for this game")
        return WsIdentity(game.id, Actor.team(team_id))

    if not tokens_match(value, game.screen_token_hash):
        raise WsAuthError(CloseCode.UNAUTHORIZED, "Invalid screen token for this game")
    return WsIdentity(game.id, Actor.screen())
