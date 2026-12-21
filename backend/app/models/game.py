from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class GameStatus(StrEnum):
    """Coarse lifecycle, for queries and the unique-code index. The exact position in
    the game (phase, question...) is the "cursor" columns below."""

    LOBBY = "lobby"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        CheckConstraint("status IN ('lobby', 'in_progress', 'finished')", name="status_valid"),
        CheckConstraint(
            "phase IN ('lobby', 'question_active', 'question_closed', 'review',"
            " 'answer_revealed', 'leaderboard', 'finished')",
            name="phase_valid",
        ),
        # A code is unique only among games that are not finished,
        # so codes can be reused after a game ends.
        Index(
            "uq_games_active_code",
            "code",
            unique=True,
            postgresql_where=text("status <> 'finished'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: a quiz with games cannot be deleted (answers point to its questions).
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id", ondelete="RESTRICT"), index=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(6))
    screen_token_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'lobby'"))
    venue_name: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # ---- live game cursor ----
    # Written in the same transaction as the answers on every state change, so a game in
    # progress can be rebuilt from Postgres alone if the state store (Redis) loses it.
    # Teams and answers come from their own tables; everything else is here.
    state_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    phase: Mapped[str] = mapped_column(String(20), server_default=text("'lobby'"))
    question_index: Mapped[int] = mapped_column(Integer, server_default=text("-1"))
    question_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    question_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the engine froze at game start: {"title", "similarity_threshold", "questions"}.
    # The quiz may be edited during the game; a rebuilt game must not see that.
    quiz_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    groups: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    leaderboard: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    # {"<team id>": score} at the last leaderboard shown; JSON keys are strings.
    last_shown_scores: Mapped[dict[str, int]] = mapped_column(JSONB, server_default=text("'{}'"))


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    # No separate index on game_id: uq_teams_game_id_name_key starts with it.
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    # normalize.team_name_key(name); NFKC may make it longer than the name itself.
    name_key: Mapped[str] = mapped_column(String(200))
    # sha256 of the team token; unique so a token maps to exactly one team.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# "Котики", "котики" and "Kотики" (Latin K) count as the same name inside one game.
# Look-alike names ("Team" / "Теаm") are one name: see normalize.team_name_key.
Index("uq_teams_game_id_name_key", Team.game_id, Team.name_key, unique=True)
# Every WebSocket connection looks a game up by code, finished games included (a screen
# may stay open after the final), so the partial unique index above cannot serve it.
Index("ix_games_code", Game.code)
