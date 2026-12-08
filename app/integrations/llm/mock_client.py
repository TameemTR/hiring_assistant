from typing import Any

from app.integrations.llm.base import LLMResponse, ToolSpec

MOCK_LABEL = "[MOCK MODE - no real AI model was called]"


class MockLLMClient:
    """Offline stand-in for development and tests. Always labelled as mock."""

    provider = "mock"
    model = "mock-model"

    async def complete(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
    ) -> LLMResponse:
        question = ""
        for item in reversed(input_items):
            if item.get("role") == "user":
                question = str(item.get("content", ""))
                break
        text = f"{MOCK_LABEL} I am the Hiring Assistant. You asked: {question[:200]}"
        return LLMResponse(
            text=text,
            output_items=[{"role": "assistant", "content": text}],
        )
