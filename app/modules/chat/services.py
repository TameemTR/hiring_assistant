import json
import logging

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from app.integrations.llm.base import LLM, run_chain
from app.integrations.llm.prompts import CHAT_PROMPT
from app.modules.applications.services import ApplicationService
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.modules.chat.tools import build_tools, execute_tool
from app.modules.knowledge.services import KnowledgeService

MAX_TOOL_ROUNDS = 4

logger = logging.getLogger("uvicorn.error")


class ChatService:
    def __init__(
        self,
        llm: LLM,
        applications: ApplicationService,
        knowledge: KnowledgeService,
    ) -> None:
        self.llm = llm
        self.applications = applications
        self.knowledge = knowledge

    async def chat(self, data: ChatRequest, user: User) -> ChatResponse:
        tools = {t.name: t for t in build_tools(self.applications, self.knowledge)}
        model = self.llm.chat.bind_tools(list(tools.values()))

        history: list[BaseMessage] = [
            HumanMessage(m.content) if m.role == "user" else AIMessage(m.content)
            for m in data.history
        ]
        messages = CHAT_PROMPT.format_messages(history=history, message=data.message)
        used_tools: list[str] = []

        # ask the model; if it wants tools, run them and ask again
        for _ in range(MAX_TOOL_ROUNDS):
            reply = await run_chain(model, messages)
            if not reply.tool_calls:
                return self._response(reply.text, used_tools)

            messages.append(reply)
            for call in reply.tool_calls:
                logger.info("model asked for tool %s", call["name"])
                used_tools.append(call["name"])
                output = await execute_tool(tools, user, call["name"], call["args"])
                messages.append(
                    ToolMessage(json.dumps(output, ensure_ascii=False), tool_call_id=call["id"])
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
