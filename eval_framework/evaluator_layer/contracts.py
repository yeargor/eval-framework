from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class EvalCase:
    case_id: str
    input_state: dict[str, Any]
    expected_output: dict[str, Any]
    messages: list[dict]
    applicable_metrics: list[str]


@dataclass(slots=True)
class MetricResult:
    key: str
    score: float
    passed: bool
    reason: str
