import enum
import uuid
from datetime import datetime, timedelta

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin


class JobStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    # Deadline passed with fewer applications than the minimum: the admin must decide.
    AWAITING_DECISION = "awaiting_decision"
    SCREENING = "screening"
    CLOSED = "closed"


class Job(Base, TimeStampMixin):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("company", "title", name="uq_job_company_title"),
        CheckConstraint("deadline_days > 0", name="deadline_days_positive"),
        CheckConstraint("min_applications > 0", name="min_applications_positive"),
        CheckConstraint(
            "mcq_pass_mark BETWEEN 0 AND 100", name="mcq_pass_mark_percent"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), index=True)
    company: Mapped[str] = mapped_column(String(150))
    location: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    required_skills: Mapped[list[str]] = mapped_column(
        ARRAY(String(60)), default=list, server_default="{}"
    )
    deadline_days: Mapped[int] = mapped_column(Integer, default=14, server_default="14")
    min_applications: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5"
    )
    mcq_pass_mark: Mapped[int] = mapped_column(
        Integer, default=60, server_default="60"
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        ),
        default=JobStatus.DRAFT,
        server_default=JobStatus.DRAFT.value,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Set when the admin approves the shortlist: the MCQ opens at this time (one source of truth).
    mcq_starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @property
    def deadline_at(self) -> datetime:
        """Applications close this many days after publishing."""
        start = self.published_at or self.created_at
        return start + timedelta(days=self.deadline_days)
