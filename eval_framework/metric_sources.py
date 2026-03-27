from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class MetricBaseline:
    scores: dict[str, float]
    source_path: str
    source_kind: str


def _coverage_to_score(count: int) -> float:
    # Heuristic baseline from case coverage only (no legacy evaluator coupling).
    # 1 case -> 0.65, 2 -> 0.70, 3 -> 0.75, 4+ -> 0.80.
    return min(0.80, 0.60 + (0.05 * max(1, count)))


def load_metric_baseline_from_dataset_cases(path: str | Path) -> MetricBaseline:
    p = Path(path)
    payload = json.loads(p.read_text(encoding="utf-8"))
    cases = payload.get("cases", [])
    if not isinstance(cases, list) or not cases:
        raise ValueError("dataset cases payload must contain non-empty 'cases' list")

    metric_counts: dict[str, int] = {}
    for case in cases:
        inputs = case.get("inputs", {}) if isinstance(case, dict) else {}
        metrics = inputs.get("applicable_metrics", [])
        if not isinstance(metrics, list):
            continue
        for metric in metrics:
            if not isinstance(metric, str):
                continue
            metric_counts[metric] = metric_counts.get(metric, 0) + 1

    if not metric_counts:
        raise ValueError("No applicable_metrics found in dataset cases")

    scores = {metric: _coverage_to_score(count) for metric, count in metric_counts.items()}
    return MetricBaseline(
        scores=scores,
        source_path=str(p.resolve()),
        source_kind="dataset-cases",
    )


def default_dataset_cases_path() -> Path:
    candidates = [Path("eval_framework/cases/examples.json")]
    for item in candidates:
        if item.exists():
            return item
    raise FileNotFoundError(
        "Cannot find dataset cases examples.json at "
        "eval_framework/cases/examples.json"
    )
