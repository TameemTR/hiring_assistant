from app.integrations.llm.base import LLMClient
from app.integrations.llm.prompts import HIRING_ASSISTANT_SYSTEM_PROMPT
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatRequest, ChatResponse


class ChatService:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def chat(self, data: ChatRequest, user: User) -> ChatResponse:
        input_items = [{"role": m.role, "content": m.content} for m in data.history]
        input_items.append({"role": "user", "content": data.message})

        result = await self.llm.complete(
            instructions=HIRING_ASSISTANT_SYSTEM_PROMPT,
            input_items=input_items,
        )
        return ChatResponse(
            reply=result.text, provider=self.llm.provider, model=self.llm.model
        )
