import logging
from dataclasses import dataclass
from typing import Any

import openai
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable

from app.core.exceptions import AppError

logger = logging.getLogger("uvicorn.error")


class LLMError(AppError):
    """Provider failed or timed out. Shown as a clean 502."""

    status_code = 502
    code = "llm_unavailable"
    message = "The AI service is not available right now. Please try again."


@dataclass
class LLM:
    """A LangChain chat model plus the names we store with results."""

    chat: BaseChatModel
    provider: str
    model: str


async def run_chain(chain: Runnable, data: Any) -> Any:
    """Run a model or chain, turning provider errors into LLMError."""
    try:
        result = await chain.ainvoke(data)
    except openai.OpenAIError as exc:
        # log the error type only, never the key or the text
        logger.warning("OpenAI call failed: %s", type(exc).__name__)
        raise LLMError() from None

    if isinstance(result, AIMessage) and result.usage_metadata:
        usage = result.usage_metadata
        logger.info("openai tokens: input=%s output=%s", usage["input_tokens"], usage["output_tokens"])
    return result
