from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError


_JUDGE_CACHE: dict[str, tuple[bool, str]] = {}
_JUDGE_CACHE_LOCK = threading.Lock()
_JUDGE_CLIENT = None
_JUDGE_CLIENT_INIT_ATTEMPTED = False
_DEFAULT_PARSE_LOG_PATH = Path("/tmp/eval_judge_parse_failures.log")


class JudgeVerdict(BaseModel):
    passed: bool = Field(default=False, description="Judge verdict pass/fail")
    reason: str = Field(default="", description="Short explanation")


class JudgePromptBuilder:
    @staticmethod
    def build_messages(*, metric_key: str, rubric: str, payload: dict[str, Any]) -> list[Any]:
        system_prompt = (
            "You are an evaluation judge for interview-agent behavior.\n"
            "Return verdict using structured output schema only.\n"
            f"Metric: {metric_key}\n"
            "Do not include markdown or extra keys.\n"
            f"Rubric:\n{rubric.strip()}"
        )
        human_prompt = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
        return [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ]


class JudgeLLMFactory:
    @staticmethod
    def create() -> "StructuredJudgeClient":
        from config import EvalJudgeLLMConfig, EvalRuntimeConfig, LLMConfig
        from agent.llm import create_llm

        judge_cfg = EvalJudgeLLMConfig()
        runtime_cfg = EvalRuntimeConfig()
        llm_cfg = LLMConfig(
            model=judge_cfg.model,
            disable_streaming=judge_cfg.disable_streaming,
            temperature=judge_cfg.temperature,
            reasoning_effort=judge_cfg.reasoning_effort,
            verbosity=judge_cfg.verbosity,
        )
        base_llm = create_llm(llm_cfg)
        structured_llm = base_llm.with_structured_output(JudgeVerdict, strict=True)
        return StructuredJudgeClient(
            structured_llm=structured_llm,
            max_retries=max(0, int(runtime_cfg.judge_max_retries)),
            retry_backoff_sec=max(0.0, float(runtime_cfg.judge_retry_backoff_sec)),
            min_interval_ms=max(0, int(runtime_cfg.judge_min_interval_ms)),
        )


class StructuredJudgeClient:
    def __init__(
        self,
        *,
        structured_llm: Any,
        max_retries: int,
        retry_backoff_sec: float,
        min_interval_ms: int,
    ) -> None:
        self._structured_llm = structured_llm
        self._max_retries = max_retries
        self._retry_backoff_sec = retry_backoff_sec
        self._min_interval_ms = min_interval_ms

    def invoke(self, messages: list[Any]) -> JudgeVerdict:
        attempts = self._max_retries + 1
        last_exc: Exception | None = None
        for idx in range(attempts):
            try:
                raw = self._structured_llm.invoke(messages)
                return self._coerce_verdict(raw)
            except Exception as exc:  # pragma: no cover - exercised through retry tests
                last_exc = exc
                if idx + 1 >= attempts:
                    raise
                if self._retry_backoff_sec > 0:
                    time.sleep(self._retry_backoff_sec)
            finally:
                if self._min_interval_ms > 0 and idx + 1 < attempts:
                    time.sleep(self._min_interval_ms / 1000.0)

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Structured judge invocation failed without explicit exception")

    @staticmethod
    def _coerce_verdict(raw: Any) -> JudgeVerdict:
        if isinstance(raw, JudgeVerdict):
            return raw
        if isinstance(raw, dict):
            return JudgeVerdict.model_validate(raw)
        model_dump = getattr(raw, "model_dump", None)
        if callable(model_dump):
            return JudgeVerdict.model_validate(model_dump())
        return JudgeVerdict.model_validate(raw)


def judge_binary(
    *,
    metric_key: str,
    rubric: str,
    payload: dict[str, Any],
) -> tuple[bool, str]:
    cache_key = _cache_key(metric_key=metric_key, rubric=rubric, payload=payload)
    with _JUDGE_CACHE_LOCK:
        if cache_key in _JUDGE_CACHE:
            return _JUDGE_CACHE[cache_key]

    judge_client = _get_judge_client()
    if judge_client is None:
        raise RuntimeError("LLM judge is unavailable for evaluator scoring")

    try:
        result = _invoke_judge(
            judge_client=judge_client,
            metric_key=metric_key,
            rubric=rubric,
            payload=payload,
        )
    except Exception as exc:
        raise RuntimeError("LLM judge invocation failed for evaluator scoring") from exc

    with _JUDGE_CACHE_LOCK:
        _JUDGE_CACHE[cache_key] = result
    return result


def _cache_key(*, metric_key: str, rubric: str, payload: dict[str, Any]) -> str:
    normalized_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return f"{metric_key}\n{rubric}\n{normalized_payload}"


def _get_judge_client() -> StructuredJudgeClient | None:
    global _JUDGE_CLIENT, _JUDGE_CLIENT_INIT_ATTEMPTED
    if _JUDGE_CLIENT_INIT_ATTEMPTED:
        return _JUDGE_CLIENT
    _JUDGE_CLIENT_INIT_ATTEMPTED = True
    try:
        _JUDGE_CLIENT = JudgeLLMFactory.create()
    except Exception:
        _JUDGE_CLIENT = None
    return _JUDGE_CLIENT


def _invoke_judge(
    *,
    judge_client: StructuredJudgeClient,
    metric_key: str,
    rubric: str,
    payload: dict[str, Any],
) -> tuple[bool, str]:
    messages = JudgePromptBuilder.build_messages(
        metric_key=metric_key,
        rubric=rubric,
        payload=payload,
    )
    try:
        verdict = judge_client.invoke(messages)
    except ValidationError as exc:
        _write_parse_failure_log(
            metric_key=metric_key,
            rubric=rubric,
            payload=payload,
            response_or_content={"validation_error": str(exc.errors())},
        )
        raise
    except Exception as exc:
        _write_parse_failure_log(
            metric_key=metric_key,
            rubric=rubric,
            payload=payload,
            response_or_content={"invoke_error": f"{type(exc).__name__}: {exc}"},
        )
        raise

    reason = verdict.reason.strip() if verdict.reason else ""
    if not reason:
        reason = "LLM judge returned no reason"
    return bool(verdict.passed), reason


def _write_parse_failure_log(
    *,
    metric_key: str,
    rubric: str,
    payload: dict[str, Any],
    response_or_content: Any,
) -> None:
    log_path_raw = os.getenv("EVAL_JUDGE_PARSE_LOG_PATH", "").strip()
    log_path = Path(log_path_raw) if log_path_raw else _DEFAULT_PARSE_LOG_PATH
    content = getattr(response_or_content, "content", response_or_content)
    response_debug = _serialize_response_for_log(response_or_content)
    entry = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "metric_key": metric_key,
        "rubric": rubric,
        "payload": payload,
        "raw_content": content,
        "raw_response": response_debug,
    }
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str))
            fh.write("\n")
    except Exception:
        return


def _serialize_response_for_log(response_or_content: Any) -> dict[str, Any]:
    response = response_or_content
    payload: dict[str, Any] = {
        "type": type(response).__name__,
        "module": type(response).__module__,
        "repr": repr(response),
    }
    if hasattr(response, "content"):
        payload["content_type"] = type(getattr(response, "content")).__name__
    if hasattr(response, "tool_calls"):
        payload["tool_calls"] = _json_safe(getattr(response, "tool_calls"))
    if hasattr(response, "invalid_tool_calls"):
        payload["invalid_tool_calls"] = _json_safe(getattr(response, "invalid_tool_calls"))
    if hasattr(response, "additional_kwargs"):
        payload["additional_kwargs"] = _json_safe(getattr(response, "additional_kwargs"))
    if hasattr(response, "response_metadata"):
        payload["response_metadata"] = _json_safe(getattr(response, "response_metadata"))
    if hasattr(response, "usage_metadata"):
        payload["usage_metadata"] = _json_safe(getattr(response, "usage_metadata"))

    model_dump = getattr(response, "model_dump", None)
    if callable(model_dump):
        try:
            payload["model_dump"] = _json_safe(model_dump())
        except Exception as exc:
            payload["model_dump_error"] = f"{type(exc).__name__}: {exc}"

    dict_method = getattr(response, "dict", None)
    if callable(dict_method):
        try:
            payload["dict_dump"] = _json_safe(dict_method())
        except Exception as exc:
            payload["dict_dump_error"] = f"{type(exc).__name__}: {exc}"
    return payload


def _json_safe(value: Any) -> Any:
    try:
        json.dumps(value, ensure_ascii=False, default=str)
        return value
    except Exception:
        return repr(value)
