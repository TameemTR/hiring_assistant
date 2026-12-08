from typing import Any

from app.integrations.llm.base import LLMResponse, ToolCall, ToolSpec

MOCK_LABEL = "[MOCK MODE - no real AI model was called]"


class MockLLMClient:
    """Offline stand-in for development and tests. Always labelled as mock.

    It picks a tool by simple keywords so the tool loop can be tested without a key.
    """

    provider = "mock"
    model = "mock-model"

    async def complete(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
    ) -> LLMResponse:
        last = input_items[-1]
        if last.get("type") == "function_call_output":
            return self._text(f"{MOCK_LABEL} Tool result: {last['output'][:1500]}")

        question = str(last.get("content", ""))
        name = self._pick_tool(question.lower())
        if tools and name:
            call_id = "mock-call-1"
            return LLMResponse(
                text="",
                tool_calls=[ToolCall(call_id=call_id, name=name, arguments={})],
                output_items=[
                    {
                        "type": "function_call",
                        "call_id": call_id,
                        "name": name,
                        "arguments": "{}",
                    }
                ],
            )
        return self._text(
            f"{MOCK_LABEL} I am the Hiring Assistant. You asked: {question[:200]}"
        )

    @staticmethod
    def _pick_tool(question: str) -> str | None:
        if "how many" in question or "pipeline" in question:
            return "get_job_pipeline_stats"
        if "applicant" in question or "candidate" in question:
            return "search_applications"
        return None

    @staticmethod
    def _text(text: str) -> LLMResponse:
        return LLMResponse(
            text=text, output_items=[{"role": "assistant", "content": text}]
        )
