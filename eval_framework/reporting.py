from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contracts import (
    validate_decision_packet,
)
from .engine import EvalFrameworkConfig
from .models import RuntimeContext, State


def _iso_utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _scores_overall_pass(scores: dict[str, float], threshold: float) -> bool:
    return bool(scores) and all(value >= threshold for value in scores.values())


def _scores_non_regression(
    *, baseline_scores: dict[str, float], final_scores: dict[str, float]
) -> bool:
    if not baseline_scores:
        return True
    return all(
        final_scores.get(metric, 0.0) >= baseline_scores.get(metric, 0.0)
        for metric in baseline_scores
    )


def build_decision_packet(
    *,
    run_id: str,
    context: RuntimeContext,
    config: EvalFrameworkConfig,
    run_ids: list[str],
    report_path: str,
    full_log_path: str,
    artifacts_path: str,
) -> dict[str, Any]:
    final_scores = dict(context.baseline_scores)
    baseline_scores = context.snapshots[0].notes.get("baseline_scores") if context.snapshots else None
    if not isinstance(baseline_scores, dict):
        baseline_scores = final_scores
    promoted_eval = None
    if context.promoted_candidate is not None:
        promoted_eval = context.eval_by_candidate.get(context.promoted_candidate.candidate_id)
    executed_runs = promoted_eval.checks if promoted_eval else 0
    evidence_run_ids = promoted_eval.run_ids if promoted_eval and promoted_eval.run_ids else run_ids
    packet = {
        "meta": {
            "run_id": run_id,
            "dataset": context.dataset,
            "phase": context.phase.value,
            "timestamp": _iso_utc_now(),
        },
        "baseline": {
            "overall_pass": _scores_overall_pass(baseline_scores, config.redline_threshold),
            "per_metric_scores": baseline_scores,
        },
        "final": {
            "overall_pass": _scores_overall_pass(final_scores, config.redline_threshold),
            "per_metric_scores": final_scores,
        },
        "stability_evidence": {
            "candidate_live_runs_target": config.candidate_live_runs,
            "candidate_live_runs_executed": executed_runs,
            "aggregation": "worst_run_per_metric",
            "run_ids": evidence_run_ids,
            "fail_fast_triggered": executed_runs < config.candidate_live_runs,
        },
        "guardrails": {
            "redline_threshold": config.redline_threshold,
            "non_regression": _scores_non_regression(
                baseline_scores=baseline_scores,
                final_scores=final_scores,
            ),
        },
        "links": {
            "full_logs": full_log_path,
            "artifacts": artifacts_path,
            "markdown_report": report_path,
        },
    }
    validate_decision_packet(packet)
    return packet


def render_decision_markdown(
    *,
    packet: dict[str, Any],
    context: RuntimeContext,
    risks: list[str] | None = None,
) -> str:
    risks = risks or []
    lines = [
        "# Eval Framework Decision Packet",
        "",
        f"- run_id: {packet['meta']['run_id']}",
        f"- dataset: {packet['meta']['dataset']}",
        f"- phase: {packet['meta']['phase']}",
        f"- timestamp: {packet['meta']['timestamp']}",
        "",
        "## Result",
        f"- baseline_pass: {packet['baseline']['overall_pass']}",
        f"- final_pass: {packet['final']['overall_pass']}",
        f"- candidate_live_runs: {packet['stability_evidence']['candidate_live_runs_executed']}/{packet['stability_evidence']['candidate_live_runs_target']}",
        f"- fail_fast_triggered: {packet['stability_evidence']['fail_fast_triggered']}",
        "",
        "## Evidence",
        f"- run_ids: {', '.join(packet['stability_evidence']['run_ids']) or '-'}",
        f"- aggregation: {packet['stability_evidence']['aggregation']}",
        f"- promoted_candidate: {context.promoted_candidate.candidate_id if context.promoted_candidate else '-'}",
        "",
        "## Guardrails",
        f"- redline_threshold: {packet['guardrails']['redline_threshold']}",
        f"- non_regression: {packet['guardrails']['non_regression']}",
        "",
        "## Risks",
    ]
    if risks:
        lines.extend([f"- {item}" for item in risks])
    else:
        lines.append("- none recorded")
    return "\n".join(lines) + "\n"


def emit_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def emit_markdown(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def emit_full_transition_log(path: Path, context: RuntimeContext) -> None:
    payload = {
        "dataset": context.dataset,
        "phase": context.phase.value,
        "final_state": context.transition_log[-1].to_state.value if context.transition_log else None,
        "transitions": [asdict(item) for item in context.transition_log],
        "snapshots": [asdict(item) for item in context.snapshots],
    }
    emit_json(path, payload)


def is_success_terminal(context: RuntimeContext) -> bool:
    if not context.transition_log:
        return False
    return context.transition_log[-1].to_state == State.S6_FINAL
