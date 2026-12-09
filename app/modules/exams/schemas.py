import uuid
from datetime import datetime

from pydantic import BaseModel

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
