import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin


class TermsAcceptance(Base, TimeStampMixin):
    """The terms and conditions form of one selected applicant: a personal expiring link and the response."""

    __tablename__ = "terms_acceptances"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # the raw token exists only in the email
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_name: Mapped[str | None] = mapped_column(String(200), nullable=True)  # the name typed as a signature


class Interview(Base, TimeStampMixin):
    """One applicant's interview. One row per applicant; one HR calendar, so one row per time slot."""

    __tablename__ = "interviews"
    __table_args__ = (
        # Two interviews can never take the same slot, even if two admins approve at the same moment.
        UniqueConstraint("scheduled_at", name="uq_interview_slot"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="interview_rating_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(String(20))  # "mock" or "google"
    calendar_event_id: Mapped[str] = mapped_column(String(200))
    meet_link: Mapped[str] = mapped_column(String(300))
    # Set when the guests were invited and the Meet link was emailed (12 hours before, or at once if later).
    link_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Interviewer feedback (recruiter or admin) ...
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recommendation: Mapped[str | None] = mapped_column(String(10), nullable=True)  # "select" or "reject"
    feedback_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ... and the admin's final decision.
    decision: Mapped[str | None] = mapped_column(String(12), nullable=True)  # "selected" or "not_selected"
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
