from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from .brief_response_metric import evaluate_brief_response
from .contracts import EvalCase, MetricResult
from .has_responded_metric import evaluate_has_responded
from .polite_tone_metric import evaluate_polite_tone


EvaluatorFn = Callable[[EvalCase, Any], MetricResult]

EVALUATOR_REGISTRY: dict[str, EvaluatorFn] = {
    "brief_response": evaluate_brief_response,
    "has_responded": evaluate_has_responded,
    "polite_tone": evaluate_polite_tone,
}


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _has_human_message(messages: list[dict[str, Any]]) -> bool:
    for item in messages:
        if isinstance(item, dict) and str(item.get("type", "")).lower() == "human":
            return True
    return False


def load_cases(path: str) -> list[EvalCase]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = payload.get("cases", [])
    result: list[EvalCase] = []
    for item in cases:
        case_id = str(item.get("id", ""))
        inputs = item.get("inputs", {}) if isinstance(item, dict) else {}
        if not isinstance(inputs, dict):
            inputs = {}
        outputs = item.get("outputs", {}) if isinstance(item, dict) else {}
        if not isinstance(outputs, dict):
            outputs = {}
        messages = inputs.get("messages", [])
        if not isinstance(messages, list):
            messages = []
        applicable_metrics = inputs.get("applicable_metrics", [])
        if not isinstance(applicable_metrics, list):
            applicable_metrics = []
        applicable_metrics = [m for m in applicable_metrics if isinstance(m, str)]
        if "has_responded" in applicable_metrics and not _has_human_message(messages):
            raise ValueError(
                f"Case '{case_id}' assigns has_responded but has no human message in inputs.messages"
            )
        result.append(
            EvalCase(
                case_id=case_id,
                input_state=inputs,
                expected_output=outputs,
                messages=messages,
                applicable_metrics=applicable_metrics,
            )
        )
    return result


def latest_human_content(case: EvalCase) -> str:
    for item in reversed(case.messages):
        if str(item.get("type", "")).lower() == "human":
            return str(item.get("content", "")).strip()
    return ""


def case_text_hash(case: EvalCase) -> str:
    parts: list[str] = [json.dumps(case.expected_output, ensure_ascii=False, sort_keys=True)]
    for item in case.messages:
        msg_type = str(item.get("type", "")).strip().lower()
        msg_content = str(item.get("content", "")).strip()
        if msg_type or msg_content:
            parts.append(f"{msg_type}:{msg_content}")
    payload = _normalize_text(" ".join(parts))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def score_metrics(
    cases: list[EvalCase],
    response_builder: Callable[[EvalCase], Any],
    *,
    metric_keys: set[str] | None = None,
) -> dict[str, float]:
    scores_by_metric: dict[str, list[float]] = {}
    for case in cases:
        applicable = set(case.applicable_metrics)
        if metric_keys is not None:
            applicable &= metric_keys
        if not applicable:
            continue
        response = response_builder(case)
        for metric in sorted(applicable):
            evaluator = EVALUATOR_REGISTRY.get(metric)
            if evaluator is None:
                continue
            score = evaluator(case, response).score
            scores_by_metric.setdefault(metric, []).append(score)

    return {
        metric: round(sum(values) / len(values), 4)
        for metric, values in scores_by_metric.items()
        if values
    }


def score_has_responded(
    cases: list[EvalCase],
    response_builder: Callable[[EvalCase], Any],
) -> float:
    scores = score_metrics(cases, response_builder, metric_keys={"has_responded"})
    return scores.get("has_responded", 0.0)
