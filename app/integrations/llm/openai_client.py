from langchain_openai import ChatOpenAI


def build_openai_chat(
    *, api_key: str, model: str, timeout: float, max_output_tokens: int, reasoning_effort: str
) -> ChatOpenAI:
    return ChatOpenAI(
        model=model,
        api_key=api_key,
        timeout=timeout,
        max_retries=1,
        max_tokens=max_output_tokens,  # cost cap per call
        reasoning={"effort": reasoning_effort},
        use_responses_api=True,
        # store=False, so keep the encrypted reasoning for the next round
        store=False,
        include=["reasoning.encrypted_content"],
    )
