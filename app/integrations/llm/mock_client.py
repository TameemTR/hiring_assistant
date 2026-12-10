import json
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool

MOCK_LABEL = "[MOCK MODE - no real AI model was called]"


class MockChatModel(BaseChatModel):
    """Fake chat model for dev/tests, picks tools by keyword."""

    @property
    def _llm_type(self) -> str:
        return "mock"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any):
        return self.bind(tools=[convert_to_openai_tool(t) for t in tools], **kwargs)

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._answer(messages, kwargs))])

    def _answer(self, messages: list[BaseMessage], kwargs: dict[str, Any]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"{MOCK_LABEL} Tool result: {last.text[:1500]}")
        question = last.text
        if kwargs.get("response_format"):
            return AIMessage(content=self._screening_json(question))
        if question.startswith("<job>"):
            return AIMessage(content=self._job_post(question))

        tool_names = {t["function"]["name"] for t in kwargs.get("tools", [])}
        name = self._pick_tool(question.lower())
        if name in tool_names:
            args = {"query": question[:300]} if name == "search_policies" else {}
            return AIMessage(
                content="",
                tool_calls=[{"name": name, "args": args, "id": "mock-call-1", "type": "tool_call"}],
            )
        return AIMessage(content=f"{MOCK_LABEL} I am the Hiring Assistant. You asked: {question[:200]}")

    @staticmethod
    def _screening_json(prompt: str) -> str:
        # score = how many required skills appear in the CV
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
    def _job_post(prompt: str) -> str:
        def field(name: str) -> str:
            found = re.search(rf"^{name}: (.*)$", prompt, re.MULTILINE)
            return found.group(1).strip() if found else ""

        return (
            f"{MOCK_LABEL}\n\nWe're hiring: {field('Title')} at {field('Company')} ({field('Location')}).\n\n"
            f"Skills we need: {field('Required skills')}.\n"
            f"Applications close on {field('Applications close')}.\n\n"
            f"Apply here: {field('APPLY_LINK')}\n\n#hiring #jobs #bangladesh"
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
