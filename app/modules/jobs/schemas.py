import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.jobs.models import JobStatus

Skill = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class JobCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    company: str = Field(min_length=2, max_length=150)
    location: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=20, max_length=10000)
    required_skills: list[Skill] = Field(default_factory=list, max_length=30)
    deadline_days: int = Field(default=14, ge=1, le=90)
    min_applications: int = Field(default=5, ge=1, le=1000)
    mcq_pass_mark: int = Field(default=60, ge=0, le=100)


class JobUpdate(BaseModel):
    """All fields optional: only the fields you send are changed."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    company: str | None = Field(default=None, min_length=2, max_length=150)
    location: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, min_length=20, max_length=10000)
    required_skills: list[Skill] | None = Field(default=None, max_length=30)
    deadline_days: int | None = Field(default=None, ge=1, le=90)
    min_applications: int | None = Field(default=None, ge=1, le=1000)
    mcq_pass_mark: int | None = Field(default=None, ge=0, le=100)
    status: JobStatus | None = None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company: str
    location: str
    description: str
    required_skills: list[str]
    deadline_days: int
    min_applications: int
    mcq_pass_mark: int
    status: JobStatus
    created_by: uuid.UUID
    published_at: datetime | None
    mcq_starts_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class JobExtend(BaseModel):
    extra_days: int = Field(ge=1, le=60, description="Days added to the deadline")


class DueJobResult(BaseModel):
    """What the deadline check did to one job."""

    job_id: uuid.UUID
    title: str
    applications: int
    min_applications: int
    new_status: JobStatus
