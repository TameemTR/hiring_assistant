import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ApplicationSummary(BaseModel):
    """One application, without email or phone: the AI does not need them."""

    application_id: uuid.UUID
    applicant_name: str
    job_title: str
    company: str
    status: str
    cv_excerpt: str


class ApplicationSearchResult(BaseModel):
    total: int
    applications: list[ApplicationSummary]


class JobPipelineStats(BaseModel):
    job_id: uuid.UUID
    title: str
    company: str
    job_status: str
    min_applications: int
    total_applications: int
    by_status: dict[str, int]


class EvaluationData(BaseModel):
    """What an evaluator needs. No applicant name, email or phone."""

    job_title: str
    company: str
    job_description: str
    required_skills: list[str]
    cv_text: str



class PublicJobResponse(BaseModel):
    """What an applicant may see. Nothing about the pipeline or other applicants."""

    id: uuid.UUID
    title: str
    company: str
    location: str
    description: str
    required_skills: list[str]
    deadline_at: datetime


class ApplicationReceipt(BaseModel):
    """Answer to an applicant: no personal data, only a confirmation."""

    application_id: uuid.UUID
    job_title: str
    message: str


class ApplicationResponse(BaseModel):
    """Staff view of one application (contact details included, CV text not)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    cv_filename: str | None
    status: str
    created_at: datetime


class ApplicationListResponse(BaseModel):
    items: list[ApplicationResponse]
    total: int
    limit: int
    offset: int
