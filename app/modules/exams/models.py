import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin


class ExamStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"


class Exam(Base, TimeStampMixin):
    """The MCQ test of one job. The admin sets the pattern; the questions come from the admin's PDF."""

    __tablename__ = "exams"
    __table_args__ = (
        CheckConstraint("total_questions BETWEEN 1 AND 50", name="exam_total_questions_range"),
        CheckConstraint("marks_per_question BETWEEN 1 AND 10", name="exam_marks_range"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 180", name="exam_duration_range"),
        CheckConstraint("window_minutes BETWEEN 15 AND 1440", name="exam_window_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # unique: one exam per job
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True)
    status: Mapped[ExamStatus] = mapped_column(
        Enum(
            ExamStatus,
            native_enum=False,
            length=10,
            values_callable=lambda e: [m.value for m in e],
        ),
        default=ExamStatus.DRAFT,
        server_default=ExamStatus.DRAFT.value,
    )
    total_questions: Mapped[int] = mapped_column(Integer)
    marks_per_question: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # How long after the MCQ start time the personal link still lets an applicant begin.
    window_minutes: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    shuffle: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # {"Python": 5, "SQL": 3}; None = any topic
    topic_split: Mapped[dict[str, int] | None] = mapped_column(JSONB, nullable=True)
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))


class ExamQuestion(Base):
    """One question from the admin's PDF. The AI only marks some of them as selected."""

    __tablename__ = "exam_questions"
    __table_args__ = (UniqueConstraint("exam_id", "position", name="uq_exam_question_position"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    exam_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)  # 1, 2, 3 ... in the PDF
    topic: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(ARRAY(Text))
    correct_index: Mapped[int] = mapped_column(Integer)
    selected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class ExamAttempt(Base, TimeStampMixin):
    """One applicant's single attempt. The link token is stored only as a hash."""

    __tablename__ = "exam_attempts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    exam_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), index=True
    )
    # unique: one attempt per applicant, so a second link is never made
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    question_order: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    option_orders: Mapped[dict[str, list[int]] | None] = mapped_column(JSONB, nullable=True)
    answers: Mapped[dict[str, int] | None] = mapped_column(JSONB, nullable=True)
    correct_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
