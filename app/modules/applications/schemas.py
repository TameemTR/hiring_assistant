import uuid

from pydantic import BaseModel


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

