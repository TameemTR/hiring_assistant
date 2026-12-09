import json
import re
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
        json_mode: bool = False,
    ) -> LLMResponse:
        last = input_items[-1]
        if json_mode:
            return self._text(self._screening_json(str(last.get("content", ""))))
        if last.get("type") == "function_call_output":
            return self._text(f"{MOCK_LABEL} Tool result: {last['output'][:1500]}")

        question = str(last.get("content", ""))
        name = self._pick_tool(question.lower())
        if tools and name:
            call_id = "mock-call-1"
            arguments = {"query": question[:300]} if name == "search_policies" else {}
            return LLMResponse(
                text="",
                tool_calls=[ToolCall(call_id=call_id, name=name, arguments=arguments)],
                output_items=[
                    {
                        "type": "function_call",
                        "call_id": call_id,
                        "name": name,
                        "arguments": json.dumps(arguments),
                    }
                ],
            )
        return self._text(
            f"{MOCK_LABEL} I am the Hiring Assistant. You asked: {question[:200]}"
        )

    @staticmethod
    def _screening_json(prompt: str) -> str:
        """Score by how many required skills the CV text mentions. Not real AI."""
        found = re.search(r"REQUIRED_SKILLS:(.*)", prompt)
        skills = [s.strip() for s in (found.group(1) if found else "").split(",") if s.strip()]
        cv = prompt.split("<cv_text>")[-1].lower()
        matched = [s for s in skills if s.lower() in cv]
        missing = [s for s in skills if s not in matched]
        score = 30 + round(70 * len(matched) / len(skills)) if skills else 50
        return json.dumps(
            {
                "score": score,
                "strengths": [f"CV mentions {s}" for s in matched[:5]],
                "gaps": [f"No mention of {s}" for s in missing[:5]],
                "reasons": f"{MOCK_LABEL} Matched {len(matched)} of {len(skills)} required skills by keyword.",
            }
        )

    @staticmethod
    def _pick_tool(question: str) -> str | None:
        if "policy" in question:
            return "search_policies"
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
