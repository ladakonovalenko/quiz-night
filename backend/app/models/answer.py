from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Answer(Base):
    """One team's answer to one question in one game. Written by the WebSocket layer (stage 4)."""

    __tablename__ = "answers"
    __table_args__ = (
        # A re-submitted answer updates this row instead of creating a new one.
        # Its index also serves "all answers to question X in game Y" (leftmost columns).
        UniqueConstraint("game_id", "question_id", "team_id", name="uq_answers_game_question_team"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    # RESTRICT: a question that has answers cannot be deleted.
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), index=True
    )
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    raw_text: Mapped[str] = mapped_column(String(200))
    normalized_text: Mapped[str] = mapped_column(String(200))
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    is_correct: Mapped[bool | None]
    points_awarded: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
