"""Games: creation with a room code, screen tokens and team joining."""

import re
import secrets

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import limits
from app.engine.normalize import team_name_key
from app.errors import AppError, conflict, not_found
from app.models import Game, GameStatus, Host, Quiz, Team
from app.schemas.game import GameCreate
from app.security import generate_token, hash_token
from app.services.quiz_service import get_owned_quiz

CODE_ATTEMPTS = 10
_CODE_PATTERN = re.compile(f"^[{limits.GAME_CODE_ALPHABET}]{{{limits.GAME_CODE_LENGTH}}}$")


def generate_game_code() -> str:
    # secrets, not random: codes must not be predictable.
    return "".join(
        secrets.choice(limits.GAME_CODE_ALPHABET) for _ in range(limits.GAME_CODE_LENGTH)
    )


def normalize_game_code(raw: str) -> str | None:
    """'  k7mp4q ' -> 'K7MP4Q'. Returns None if it cannot be a valid code."""
    code = raw.strip().upper()
    return code if _CODE_PATTERN.match(code) else None


# ---------- host side ----------


async def create_game(session: AsyncSession, host: Host, data: GameCreate) -> tuple[Game, str]:
    quiz = await get_owned_quiz(session, host, data.quiz_id)
    if not any(r.questions for r in quiz.rounds):
        raise conflict("quiz_empty", "Add at least one question before starting a game")

    screen_token = generate_token()

    # A code may collide with another active game; the partial unique index
    # catches it and we simply try a new code.
    for _ in range(CODE_ATTEMPTS):
        game = Game(
            quiz_id=quiz.id,
            host_id=host.id,
            code=generate_game_code(),
            screen_token_hash=hash_token(screen_token),
            status=GameStatus.LOBBY,
            venue_name=data.venue_name,
        )
        try:
            # SAVEPOINT: a failed insert rolls back only this attempt.
            async with session.begin_nested():
                session.add(game)
            await session.commit()
        except IntegrityError:
            continue
        await session.refresh(game)
        return game, screen_token

    raise AppError(503, "code_generation_failed", "Could not generate a free game code")


async def list_games(session: AsyncSession, host: Host) -> list[Game]:
    games = await session.scalars(
        select(Game).where(Game.host_id == host.id).order_by(Game.created_at.desc())
    )
    return list(games)


async def get_owned_game(session: AsyncSession, host: Host, game_id: int) -> Game:
    game = await session.scalar(select(Game).where(Game.id == game_id, Game.host_id == host.id))
    if game is None:
        raise not_found("game_not_found", "Game not found")
    return game


async def rotate_screen_token(session: AsyncSession, host: Host, game_id: int) -> str:
    """Issues a new screen token; the old screen link stops working."""
    game = await get_owned_game(session, host, game_id)
    if game.status == GameStatus.FINISHED:
        raise conflict("game_finished", "The game is already finished")
    screen_token = generate_token()
    game.screen_token_hash = hash_token(screen_token)
    await session.commit()
    return screen_token


async def list_teams(session: AsyncSession, host: Host, game_id: int) -> list[Team]:
    game = await get_owned_game(session, host, game_id)
    teams = await session.scalars(
        select(Team).where(Team.game_id == game.id).order_by(Team.joined_at, Team.id)
    )
    return list(teams)


# ---------- public side (teams) ----------


async def get_active_game_by_code(
    session: AsyncSession, raw_code: str, *, for_update: bool = False
) -> Game:
    code = normalize_game_code(raw_code)
    if code is None:
        raise not_found("game_not_found", "No active game with this code")

    query = select(Game).where(Game.code == code, Game.status != GameStatus.FINISHED)
    if for_update:
        # Locks the game row until commit: concurrent joins wait in line.
        query = query.with_for_update()

    game = await session.scalar(query)
    if game is None:
        raise not_found("game_not_found", "No active game with this code")
    return game


async def get_quiz_title(session: AsyncSession, quiz_id: int) -> str:
    title = await session.scalar(select(Quiz.title).where(Quiz.id == quiz_id))
    return title or ""


async def join_game(session: AsyncSession, raw_code: str, team_name: str) -> tuple[Team, Game, str]:
    game = await get_active_game_by_code(session, raw_code, for_update=True)

    team_count = await session.scalar(
        select(func.count()).select_from(Team).where(Team.game_id == game.id)
    )
    if (team_count or 0) >= limits.MAX_TEAMS_PER_GAME:
        raise conflict("game_full", f"This game already has {limits.MAX_TEAMS_PER_GAME} teams")

    name_key = team_name_key(team_name)
    name_taken = await session.scalar(
        select(exists().where(Team.game_id == game.id, Team.name_key == name_key))
    )
    if name_taken:
        raise conflict("team_name_taken", "A team with this name has already joined")

    team_token = generate_token()
    team = Team(
        game_id=game.id, name=team_name, name_key=name_key, token_hash=hash_token(team_token)
    )
    session.add(team)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise conflict("team_name_taken", "A team with this name has already joined") from error

    await session.refresh(team)
    return team, game, team_token
