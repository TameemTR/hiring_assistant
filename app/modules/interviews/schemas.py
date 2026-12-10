import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ApproveRequest(BaseModel):
    """Approve these applicants (who passed the MCQ) for an interview. One slot is found for each."""

    application_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    # Do not schedule earlier than this (must include a time zone). Default: 24 hours from now.
    not_before: datetime | None = None

    @field_validator("not_before")
    @classmethod
    def _needs_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("not_before needs a time zone, for example +06:00")
        return value.astimezone(UTC) if value else None


class FeedbackRequest(BaseModel):
    """The interviewer's notes. Job-related points only: skills, experience, communication."""

    feedback: str = Field(min_length=10, max_length=4000)
    rating: int = Field(ge=1, le=5)
    recommendation: Literal["select", "reject"]

    @field_validator("feedback")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("feedback must have at least 10 characters")
        return value


class DecisionRequest(BaseModel):
    """The admin's final decision. It may differ from the interviewer's recommendation."""

    decision: Literal["selected", "not_selected"]


class InterviewResponse(BaseModel):
    interview_id: uuid.UUID
    application_id: uuid.UUID
    applicant_name: str
    applicant_email: str
    scheduled_at: datetime
    ends_at: datetime
    meet_link: str
    provider: str
    link_sent_at: datetime | None
    feedback: str | None
    rating: int | None
    recommendation: str | None
    feedback_at: datetime | None
    decision: str | None
    decided_at: datetime | None


class InterviewListResponse(BaseModel):
    job_id: uuid.UUID
    items: list[InterviewResponse]


class LinkRunResult(BaseModel):
    queued: int  # interviews whose Meet link emails were queued in this run


class ApproveResult(BaseModel):
    scheduled: int
    already_scheduled: int
    emails_queued: int
    items: list[InterviewResponse]
