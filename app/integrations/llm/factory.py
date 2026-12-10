from functools import lru_cache

from app.core.config import get_settings
from app.integrations.llm.base import LLM
from app.integrations.llm.mock_client import MockChatModel
from app.integrations.llm.openai_client import build_openai_chat


@lru_cache
def get_llm() -> LLM:
    settings = get_settings()
    if settings.LLM_PROVIDER == "openai":
        chat = build_openai_chat(
            api_key=settings.LLM_API_KEY.get_secret_value(),
            model=settings.LLM_MODEL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_output_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
            reasoning_effort=settings.LLM_REASONING_EFFORT,
        )
        return LLM(chat=chat, provider="openai", model=settings.LLM_MODEL)
    return LLM(chat=MockChatModel(), provider="mock", model="mock-model")
