import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.exams.models import ExamStatus


class ExamSettings(BaseModel):
    """The pattern the admin chooses. The form fields are already range-checked by FastAPI."""

    total_questions: int
    marks_per_question: int
    duration_minutes: int
    window_minutes: int
    shuffle: bool
    topic_split: dict[str, int] | None = None


class ExamQuestionResponse(BaseModel):
    position: int
    topic: str
    text: str
    options: list[str]
    correct_index: int  # admin only: the applicant endpoints never send this


class ExamPreview(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    status: ExamStatus
    total_questions: int
    marks_per_question: int
    max_score: int
    duration_minutes: int
    window_minutes: int
    shuffle: bool
    topic_split: dict[str, int] | None
    source_filename: str | None
    bank_size: int
    bank_topics: dict[str, int]
    selected: list[ExamQuestionResponse]
    created_at: datetime


# ---- applicant side (public link, no login). Nothing here ever carries a correct answer.

class PublicExamInfo(BaseModel):
    job_title: str
    company: str
    applicant_name: str
    # not_open_yet | ready | in_progress | submitted | expired | time_over
    state: str
    opens_at: datetime | None
    closes_at: datetime  # last moment to start
    duration_minutes: int
    total_questions: int
    message: str


class PublicQuestion(BaseModel):
    id: str
    text: str
    options: list[str]  # already in this applicant's order


class StartedExam(BaseModel):
    ends_at: datetime
    remaining_seconds: int
    questions: list[PublicQuestion]


class SubmitRequest(BaseModel):
    # question id -> the position (0, 1, 2 ...) of the option as it was shown to the applicant
    answers: dict[str, int] = Field(default_factory=dict, max_length=50)


class SubmitReceipt(BaseModel):
    on_time: bool
    message: str


# ---- admin / recruiter view of the results

class AttemptResult(BaseModel):
    application_id: uuid.UUID
    applicant_name: str
    applicant_email: str
    state: str  # not_started | in_progress | submitted | time_over
    started_at: datetime | None
    submitted_at: datetime | None
    score: int | None
    max_score: int | None
    percent: float | None
    passed: bool | None


class ExamResults(BaseModel):
    job_id: uuid.UUID
    pass_mark: int
    links_sent: int
    submitted: int
    passed: int
    items: list[AttemptResult]
