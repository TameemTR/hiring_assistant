import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin


class ScreeningResult(Base, TimeStampMixin):
    """The AI's opinion of one application, plus the admin's optional override."""

    __tablename__ = "screening_results"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="screening_score_percent"),
        CheckConstraint(
            "override_score IS NULL OR override_score BETWEEN 0 AND 100",
            name="screening_override_percent",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # unique: one result per application, so running twice never duplicates
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    score: Mapped[int] = mapped_column(Integer)
    strengths: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    gaps: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    reasons: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(100))
    override_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    override_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    overridden_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )

    @property
    def final_score(self) -> int:
        return self.override_score if self.override_score is not None else self.score
