from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class CoverageCase:
    metric: str
    context_key: str
    text_hash: str


@dataclass(slots=True)
class CoverageReport:
    metric_case_count: dict[str, int]
    metric_context_count: dict[str, int]
    metric_unique_hash_count: dict[str, int]
    failed_metrics_case_count: list[str] = field(default_factory=list)
    failed_metrics_context_count: list[str] = field(default_factory=list)
    failed_metrics_hash_distinctness: list[str] = field(default_factory=list)

    @property
    def can_enter_phase_b(self) -> bool:
        return (
            not self.failed_metrics_case_count
            and not self.failed_metrics_context_count
            and not self.failed_metrics_hash_distinctness
        )


def evaluate_phase_a_coverage(
    *,
    cases: list[CoverageCase],
    min_cases_per_metric: int = 4,
    min_contexts_per_metric: int = 3,
) -> CoverageReport:
    case_count: dict[str, int] = {}
    contexts_by_metric: dict[str, set[str]] = {}
    hashes_by_metric: dict[str, set[str]] = {}
    for case in cases:
        case_count[case.metric] = case_count.get(case.metric, 0) + 1
        contexts_by_metric.setdefault(case.metric, set()).add(case.context_key)
        hashes_by_metric.setdefault(case.metric, set()).add(case.text_hash)

    context_count = {metric: len(ctx) for metric, ctx in contexts_by_metric.items()}
    unique_hash_count = {metric: len(hashes) for metric, hashes in hashes_by_metric.items()}
    failed_case = sorted(
        metric for metric, count in case_count.items() if count < min_cases_per_metric
    )
    failed_context = sorted(
        metric
        for metric, count in context_count.items()
        if count < min_contexts_per_metric
    )
    failed_hash = sorted(
        metric
        for metric, count in unique_hash_count.items()
        if count < case_count.get(metric, 0)
    )
    return CoverageReport(
        metric_case_count=case_count,
        metric_context_count=context_count,
        metric_unique_hash_count=unique_hash_count,
        failed_metrics_case_count=failed_case,
        failed_metrics_context_count=failed_context,
        failed_metrics_hash_distinctness=failed_hash,
    )
