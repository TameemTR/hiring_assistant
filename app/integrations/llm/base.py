from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.exceptions import AppError


class LLMError(AppError):
    """The AI provider failed or timed out. Shown to users as a clean 502."""

    status_code = 502
    code = "llm_unavailable"
    message = "The AI service is not available right now. Please try again."


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema of the arguments


@dataclass
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    # Items to append to the conversation before sending tool results back.
    output_items: list[dict[str, Any]] = field(default_factory=list)


class LLMClient(Protocol):
    provider: str
    model: str

    async def complete(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,  # ask for one JSON object as the answer
    ) -> LLMResponse: ...
