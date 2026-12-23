"""Games: creation with a room code, screen tokens and team joining."""

import re
import secrets

from django.db import IntegrityError, transaction
from django.db.models import QuerySet

from accounts.models import Host
from common import limits
from common.errors import AppError, conflict, not_found
from common.security import generate_token, hash_token
from games.engine.normalize import team_name_key
from games.models import Game, GameStatus, Team
from quizzes.models import Question
from quizzes.services import get_owned_quiz

CODE_ATTEMPTS = 10
_CODE_PATTERN = re.compile(f"^[{limits.GAME_CODE_ALPHABET}]{{{limits.GAME_CODE_LENGTH}}}$")


def generate_game_code() -> str:
    # secrets, not random: codes must not be predictable.
    return "".join(
        secrets.choice(limits.GAME_CODE_ALPHABET) for _ in range(limits.GAME_CODE_LENGTH)
    )


def normalize_game_code(raw: str) -> str | None:
    """'  k7mp4q ' -> 'K7MP4Q'. None if it cannot be a valid code."""
    code = raw.strip().upper()
    return code if _CODE_PATTERN.match(code) else None


# ---------- host side ----------


def create_game(host: Host, quiz_id: int, venue_name: str | None) -> tuple[Game, str]:
    quiz = get_owned_quiz(host, quiz_id)
    if not Question.objects.filter(round__quiz=quiz).exists():
        raise conflict("quiz_empty", "Add at least one question before starting a game")
    screen_token = generate_token()
    # A code may collide with another active game; the partial unique index catches it
    # and we simply try a new code (a savepoint rolls back only this attempt).
    for _ in range(CODE_ATTEMPTS):
        try:
            with transaction.atomic():
                game = Game.objects.create(
                    quiz=quiz,
                    host=host,
                    code=generate_game_code(),
                    screen_token_hash=hash_token(screen_token),
                    status=GameStatus.LOBBY,
                    venue_name=venue_name,
                )
        except IntegrityError:
            continue
        return game, screen_token
    raise AppError(503, "code_generation_failed", "Could not generate a free game code")


def list_games(host: Host) -> QuerySet[Game]:
    return Game.objects.filter(host=host).order_by("-created_at", "-id")


def get_owned_game(host: Host, game_id: int) -> Game:
    game = Game.objects.filter(id=game_id, host=host).first()
    if game is None:
        raise not_found("game_not_found", "Game not found")
    return game


def rotate_screen_token(host: Host, game_id: int) -> str:
    """Issues a new screen token; the old screen link stops working."""
    game = get_owned_game(host, game_id)
    if game.status == GameStatus.FINISHED:
        raise conflict("game_finished", "The game is already finished")
    screen_token = generate_token()
    game.screen_token_hash = hash_token(screen_token)
    game.save(update_fields=["screen_token_hash"])
    return screen_token


def list_teams(host: Host, game_id: int) -> QuerySet[Team]:
    game = get_owned_game(host, game_id)
    return Team.objects.filter(game=game).order_by("joined_at", "id")


# ---------- public side (teams) ----------


def get_active_game_by_code(raw_code: str, *, for_update: bool = False) -> Game:
    code = normalize_game_code(raw_code)
    if code is None:
        raise not_found("game_not_found", "No active game with this code")
    query = Game.objects.filter(code=code).exclude(status=GameStatus.FINISHED)
    if for_update:
        # Locks the game row until commit: concurrent joins wait in line.
        query = query.select_for_update()
    game = query.select_related("quiz").first()
    if game is None:
        raise not_found("game_not_found", "No active game with this code")
    return game


def join_game(raw_code: str, team_name: str) -> tuple[Team, Game, str]:
    with transaction.atomic():
        game = get_active_game_by_code(raw_code, for_update=True)
        if Team.objects.filter(game=game).count() >= limits.MAX_TEAMS_PER_GAME:
            raise conflict("game_full", f"This game already has {limits.MAX_TEAMS_PER_GAME} teams")
        name_key = team_name_key(team_name)
        if Team.objects.filter(game=game, name_key=name_key).exists():
            raise conflict("team_name_taken", "A team with this name has already joined")
        team_token = generate_token()
        try:
            with transaction.atomic():
                team = Team.objects.create(
                    game=game, name=team_name, name_key=name_key, token_hash=hash_token(team_token)
                )
        except IntegrityError as error:
            raise conflict("team_name_taken", "A team with this name has already joined") from error
    return team, game, team_token
