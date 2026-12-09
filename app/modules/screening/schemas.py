import uuid
from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class ScreeningOutput(BaseModel):
    """What the AI must return. Anything else is rejected, never stored."""

    score: int = Field(ge=0, le=100)
    strengths: list[ShortText] = Field(max_length=5)
    gaps: list[ShortText] = Field(max_length=5)
    reasons: str = Field(min_length=1, max_length=1000)


class ScreeningResultResponse(BaseModel):
    application_id: uuid.UUID
    applicant_name: str
    applicant_email: str
    application_status: str
    ai_score: int
    final_score: int
    override_score: int | None
    override_note: str | None
    strengths: list[str]
    gaps: list[str]
    reasons: str
    provider: str
    model: str


class ScreeningListResponse(BaseModel):
    job_id: uuid.UUID
    items: list[ScreeningResultResponse]
    not_screened_yet: int


class ScreeningRunResult(BaseModel):
    screened: int
    failed: int
    remaining: int
    message: str


class OverrideRequest(BaseModel):
    score: int = Field(ge=0, le=100)
    note: str | None = Field(default=None, max_length=500)


class ShortlistRequest(BaseModel):
    application_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    # The MCQ date told to the shortlisted applicants (must include a time zone, e.g. +06:00).
    mcq_starts_at: datetime

    @field_validator("mcq_starts_at")
    @classmethod
    def _future_with_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Include a time zone, for example 2026-12-20T10:00:00+06:00.")
        if value <= datetime.now(UTC):
            raise ValueError("The MCQ date must be in the future.")
        return value


class ShortlistResult(BaseModel):
    shortlisted: int
    emails_queued: int
