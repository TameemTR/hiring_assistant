import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin


class PostStatus(str, enum.Enum):
    DRAFT = "draft"  # written by the AI (or edited by the admin), not posted yet
    POSTED = "posted"  # posted through the app or by hand; text is final


class JobPost(Base, TimeStampMixin):
    """The LinkedIn post of one job. One row per job; a repost replaces the draft."""

    __tablename__ = "job_posts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[PostStatus] = mapped_column(
        Enum(PostStatus, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e]),
        default=PostStatus.DRAFT,
        server_default=PostStatus.DRAFT.value,
    )
    # "mock" / "openai" for the draft; "mock" / "linkedin" / "manual" for how it was posted.
    drafted_by: Mapped[str] = mapped_column(String(20))
    posted_via: Mapped[str | None] = mapped_column(String(20), nullable=True)
    post_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
