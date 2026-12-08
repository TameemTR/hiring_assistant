from functools import lru_cache

from app.core.config import get_settings
from app.integrations.llm.base import LLMClient
from app.integrations.llm.mock_client import MockLLMClient
from app.integrations.llm.openai_client import OpenAIClient


@lru_cache
def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.LLM_PROVIDER == "openai":
        return OpenAIClient(
            api_key=settings.LLM_API_KEY.get_secret_value(),
            model=settings.LLM_MODEL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_output_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
            reasoning_effort=settings.LLM_REASONING_EFFORT,
        )
    return MockLLMClient()
