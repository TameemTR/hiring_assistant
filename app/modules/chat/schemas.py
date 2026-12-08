from typing import Literal

from pydantic import BaseModel, Field


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[HistoryMessage] = Field(
        default_factory=list,
        max_length=30,
        description="Previous messages in this conversation, oldest first.",
    )


class ChatResponse(BaseModel):
    reply: str
    tool_calls: list[str] = []
    provider: str
    model: str
