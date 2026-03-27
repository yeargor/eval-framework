from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from config import LLMConfig


def create_llm(config: LLMConfig | None = None) -> BaseChatModel:
    cfg = config or LLMConfig()
    kwargs: dict[str, Any] = {
        "model": cfg.model,
        "temperature": cfg.temperature,
        "disable_streaming": cfg.disable_streaming,
        "use_responses_api": True,
    }
    if cfg.reasoning_effort:
        kwargs["reasoning_effort"] = cfg.reasoning_effort
    if cfg.verbosity:
        kwargs["verbosity"] = cfg.verbosity

    return ChatOpenAI(**kwargs)
