import json
import logging

from app.integrations.llm.base import LLMClient
from app.integrations.llm.prompts import HIRING_ASSISTANT_SYSTEM_PROMPT
from app.modules.applications.services import ApplicationService
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.modules.chat.tools import TOOLS, execute_tool
from app.modules.knowledge.services import KnowledgeService

MAX_TOOL_ROUNDS = 4

logger = logging.getLogger("uvicorn.error")


class ChatService:
    def __init__(
        self,
        llm: LLMClient,
        applications: ApplicationService,
        knowledge: KnowledgeService,
    ) -> None:
        self.llm = llm
        self.applications = applications
        self.knowledge = knowledge

    async def chat(self, data: ChatRequest, user: User) -> ChatResponse:
        input_items = [{"role": m.role, "content": m.content} for m in data.history]
        input_items.append({"role": "user", "content": data.message})
        used_tools: list[str] = []

        # Ask the model. If it wants a tool, run it, send the result back, ask again.
        for _ in range(MAX_TOOL_ROUNDS):
            result = await self.llm.complete(
                instructions=HIRING_ASSISTANT_SYSTEM_PROMPT,
                input_items=input_items,
                tools=TOOLS,
            )
            if not result.tool_calls:
                return self._response(result.text, used_tools)

            input_items.extend(result.output_items)
            for call in result.tool_calls:
                logger.info("model asked for tool %s", call.name)
                used_tools.append(call.name)
                output = await execute_tool(
                    self.applications,
                    self.knowledge,
                    user,
                    call.name,
                    call.arguments,
                )
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": json.dumps(output, ensure_ascii=False),
                    }
                )

        return self._response(
            "Sorry, I could not finish that. Please ask in a simpler way.", used_tools
        )

    def _response(self, text: str, used_tools: list[str]) -> ChatResponse:
        return ChatResponse(
            reply=text,
            tool_calls=used_tools,
            provider=self.llm.provider,
            model=self.llm.model,
        )
