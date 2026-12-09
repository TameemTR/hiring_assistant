import json
import logging
from typing import Any

import openai
from openai import AsyncOpenAI

from app.integrations.llm.base import LLMError, LLMResponse, ToolCall, ToolSpec


logger = logging.getLogger("uvicorn.error")


class OpenAIClient:
    provider = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: float,
        max_output_tokens: int,
        reasoning_effort: str,
    ):
        self.reasoning_effort = reasoning_effort
        self.model = model
        self.max_output_tokens = max_output_tokens
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout, max_retries=1)

    async def complete(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {}
        if json_mode:
            kwargs["text"] = {"format": {"type": "json_object"}}
        if tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                    "strict": False,  # our tools have optional arguments
                }
                for t in tools
            ]
        try:
            response = await self._client.responses.create(
                model=self.model,
                instructions=instructions,
                input=input_items,
                max_output_tokens=self.max_output_tokens,
                reasoning={"effort": self.reasoning_effort},
                store=False,
                **kwargs,
            )
        except openai.OpenAIError as exc:
            # Error type only: never log the key or the conversation.
            logger.warning("OpenAI call failed: %s %s", type(exc).__name__, getattr(exc, "code", ""))
            # Never leak provider details (or the key) to the client.
            raise LLMError() from None

        if response.usage:  # to watch the cost
            logger.info(
                "openai tokens: input=%s output=%s",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

        tool_calls = [
            ToolCall(
                call_id=item.call_id,
                name=item.name,
                arguments=json.loads(item.arguments or "{}"),
            )
            for item in response.output
            if item.type == "function_call"
        ]
        output_items = [item.model_dump(exclude_none=True) for item in response.output]
        text = response.output_text or ""
        if not text and not tool_calls:
            raise LLMError("The AI service returned an empty answer. Please try again.")
        return LLMResponse(text=text, tool_calls=tool_calls, output_items=output_items)
