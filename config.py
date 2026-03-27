from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)


class TargetConfig(BaseSettings):
    target_path: str = os.getenv("TARGET_PATH", "agent/prompt.py")


class LLMConfig(BaseSettings):
    model: str = os.getenv("AGENT_MODEL", "gpt-5.2-mini")
    disable_streaming: bool = os.getenv("AGENT_DISABLE_STREAMING", "true").lower() == "true"
    temperature: float = float(os.getenv("AGENT_TEMPERATURE", "0.2"))
    reasoning_effort: str | None = os.getenv("AGENT_REASONING_EFFORT", "low")
    verbosity: str | None = os.getenv("AGENT_VERBOSITY")


class EvalJudgeLLMConfig(BaseSettings):
    provider: str = os.getenv("EVAL_JUDGE_PROVIDER", "openai")
    model: str = os.getenv("EVAL_JUDGE_MODEL", "gpt-5.2")
    disable_streaming: bool = os.getenv("EVAL_JUDGE_DISABLE_STREAMING", "true").lower() == "true"
    temperature: float = float(os.getenv("EVAL_JUDGE_TEMPERATURE", "0.0"))
    reasoning_effort: str | None = os.getenv("EVAL_JUDGE_REASONING_EFFORT", "low")
    verbosity: str | None = os.getenv("EVAL_JUDGE_VERBOSITY")


class EvalRuntimeConfig(BaseSettings):
    judge_request_timeout_sec: float = float(os.getenv("EVAL_JUDGE_REQUEST_TIMEOUT_SEC", "45"))
    judge_max_retries: int = int(os.getenv("EVAL_JUDGE_MAX_RETRIES", "2"))
    judge_retry_backoff_sec: float = float(os.getenv("EVAL_JUDGE_RETRY_BACKOFF_SEC", "1.0"))
    judge_min_interval_ms: int = int(os.getenv("EVAL_JUDGE_MIN_INTERVAL_MS", "0"))
    shard_concurrency: int = int(os.getenv("EVAL_SHARD_CONCURRENCY", "1"))
