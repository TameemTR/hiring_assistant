import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EmailResponse(BaseModel):
    """No body here: it can hold a personal exam link."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID | None
    kind: str
    to_email: str
    subject: str
    status: str
    attempts: int
    last_error: str | None
    provider: str | None
    sent_at: datetime | None
    created_at: datetime


class EmailListResponse(BaseModel):
    items: list[EmailResponse]
    total: int
    limit: int
    offset: int


class SendSummary(BaseModel):
    sent: int
    failed: int
    message: str
