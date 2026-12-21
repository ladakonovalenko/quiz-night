from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func

# Imported under another name: Question has a column called `text`, which would shadow it.
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Quiz(Base):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("similarity_threshold BETWEEN 50 AND 100", name="similarity_range"),
        CheckConstraint("default_answer_time_sec BETWEEN 5 AND 600", name="answer_time_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    default_answer_time_sec: Mapped[int] = mapped_column(Integer, server_default=sql_text("60"))
    similarity_threshold: Mapped[int] = mapped_column(Integer, server_default=sql_text("85"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    rounds: Mapped[list["Round"]] = relationship(
        back_populates="quiz",
        order_by="Round.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Round(Base):
    __tablename__ = "rounds"

    id: Mapped[int] = mapped_column(primary_key=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"), index=True)
    # 1-based, contiguous inside a quiz. Kept in order by the quiz service.
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(120))

    quiz: Mapped[Quiz] = relationship(back_populates="rounds")
    questions: Mapped[list["Question"]] = relationship(
        back_populates="round",
        order_by="Question.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("points BETWEEN 1 AND 10", name="points_range"),
        CheckConstraint(
            "answer_time_sec IS NULL OR answer_time_sec BETWEEN 5 AND 600",
            name="answer_time_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    correct_answer: Mapped[str] = mapped_column(String(200))
    accepted_variants: Mapped[list[str]] = mapped_column(
        ARRAY(String(200)), server_default=sql_text("'{}'")
    )
    # NULL means "use the quiz default".
    answer_time_sec: Mapped[int | None]
    points: Mapped[int] = mapped_column(Integer, server_default=sql_text("1"))
    explanation: Mapped[str | None] = mapped_column(Text)

    round: Mapped[Round] = relationship(back_populates="questions")
