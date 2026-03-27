from __future__ import annotations

from datetime import datetime
from typing import Any


DECISION_PACKET_REQUIRED_TOP = {
    "meta",
    "baseline",
    "final",
    "stability_evidence",
    "guardrails",
    "links",
}

OPERATOR_CANDIDATE_MANIFEST_REQUIRED_TOP = {"candidates"}

CANDIDATE_EVALS_REQUIRED_TOP = {"evaluations"}


DECISION_PACKET_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": sorted(DECISION_PACKET_REQUIRED_TOP),
}

def _require_exact_keys(payload: dict[str, Any], expected: set[str], field: str) -> None:
    keys = set(payload.keys())
    if keys != expected:
        raise ValueError(
            f"{field} keys mismatch: expected={sorted(expected)} got={sorted(keys)}"
        )


def _is_rfc3339_utc(timestamp: str) -> bool:
    if not timestamp.endswith("Z"):
        return False
    try:
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _validate_score_map(scores: dict[str, Any], field: str) -> None:
    if not isinstance(scores, dict):
        raise ValueError(f"{field} must be a map")
    for metric, value in scores.items():
        if not isinstance(metric, str):
            raise ValueError(f"{field} metric keys must be strings")
        if not isinstance(value, (int, float)):
            raise ValueError(f"{field}.{metric} must be numeric")
        if value < 0 or value > 1:
            raise ValueError(f"{field}.{metric} must be in [0..1]")


def _require_non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty string")
    return value.strip()


def validate_decision_packet(payload: dict[str, Any]) -> None:
    _require_exact_keys(payload, DECISION_PACKET_REQUIRED_TOP, "decision_packet")

    meta = payload["meta"]
    _require_exact_keys(meta, {"run_id", "dataset", "phase", "timestamp"}, "meta")
    if not all(isinstance(meta[k], str) for k in ("run_id", "dataset", "phase", "timestamp")):
        raise ValueError("meta fields must be strings")
    if not _is_rfc3339_utc(meta["timestamp"]):
        raise ValueError("meta.timestamp must be RFC3339 UTC")

    for section in ("baseline", "final"):
        block = payload[section]
        _require_exact_keys(block, {"overall_pass", "per_metric_scores"}, section)
        if not isinstance(block["overall_pass"], bool):
            raise ValueError(f"{section}.overall_pass must be boolean")
        _validate_score_map(block["per_metric_scores"], f"{section}.per_metric_scores")

    stability = payload["stability_evidence"]
    _require_exact_keys(
        stability,
        {
            "candidate_live_runs_target",
            "candidate_live_runs_executed",
            "aggregation",
            "run_ids",
            "fail_fast_triggered",
        },
        "stability_evidence",
    )
    if (
        not isinstance(stability["candidate_live_runs_target"], int)
        or stability["candidate_live_runs_target"] < 1
    ):
        raise ValueError("stability_evidence.candidate_live_runs_target must be int >= 1")
    if (
        not isinstance(stability["candidate_live_runs_executed"], int)
        or stability["candidate_live_runs_executed"] < 0
    ):
        raise ValueError("stability_evidence.candidate_live_runs_executed must be int >= 0")
    if not isinstance(stability["aggregation"], str) or not stability["aggregation"].strip():
        raise ValueError("stability_evidence.aggregation must be non-empty string")
    if not isinstance(stability["run_ids"], list) or not all(
        isinstance(x, str) for x in stability["run_ids"]
    ):
        raise ValueError("stability_evidence.run_ids must be array<string>")
    if not isinstance(stability["fail_fast_triggered"], bool):
        raise ValueError("stability_evidence.fail_fast_triggered must be boolean")

    guardrails = payload["guardrails"]
    _require_exact_keys(
        guardrails,
        {"redline_threshold", "non_regression"},
        "guardrails",
    )
    if not isinstance(guardrails["redline_threshold"], (int, float)):
        raise ValueError("guardrails.redline_threshold must be numeric")
    if not isinstance(guardrails["non_regression"], bool):
        raise ValueError("guardrails.non_regression must be boolean")

    links = payload["links"]
    _require_exact_keys(links, {"full_logs", "artifacts", "markdown_report"}, "links")
    if not all(isinstance(links[k], str) for k in ("full_logs", "artifacts", "markdown_report")):
        raise ValueError("links fields must be strings")


def validate_operator_candidate_manifest(payload: dict[str, Any]) -> None:
    _require_exact_keys(
        payload,
        OPERATOR_CANDIDATE_MANIFEST_REQUIRED_TOP,
        "operator_candidate_manifest",
    )
    candidates = payload["candidates"]
    if not isinstance(candidates, list):
        raise ValueError("candidates must be array")
    if len(candidates) < 2 or len(candidates) > 3:
        raise ValueError("candidates length must be in [2..3]")

    expected_item_keys = {
        "candidate_id",
        "patch_artifact_path",
        "changed_files",
        "evidence_key",
        "delta_ratio",
        "baseline_commit_sha",
        "isolation_branch",
    }
    seen_ids: set[str] = set()
    seen_branches: set[str] = set()
    baseline_commits: set[str] = set()
    for idx, item in enumerate(candidates):
        if not isinstance(item, dict):
            raise ValueError(f"candidates[{idx}] must be object")
        _require_exact_keys(item, expected_item_keys, f"candidates[{idx}]")
        candidate_id = _require_non_empty_string(
            item["candidate_id"], f"candidates[{idx}].candidate_id"
        )
        patch_path = _require_non_empty_string(
            item["patch_artifact_path"], f"candidates[{idx}].patch_artifact_path"
        )
        evidence_key = _require_non_empty_string(
            item["evidence_key"], f"candidates[{idx}].evidence_key"
        )
        baseline_commit = _require_non_empty_string(
            item["baseline_commit_sha"], f"candidates[{idx}].baseline_commit_sha"
        )
        branch = _require_non_empty_string(
            item["isolation_branch"], f"candidates[{idx}].isolation_branch"
        )

        if candidate_id in seen_ids:
            raise ValueError(f"duplicate candidate_id: {candidate_id}")
        seen_ids.add(candidate_id)

        if branch in seen_branches:
            raise ValueError(f"duplicate isolation_branch: {branch}")
        seen_branches.add(branch)

        baseline_commits.add(baseline_commit)

        changed_files = item["changed_files"]
        if not isinstance(changed_files, list) or not changed_files:
            raise ValueError(f"candidates[{idx}].changed_files must be non-empty array")
        if not all(isinstance(path, str) and path.strip() for path in changed_files):
            raise ValueError(f"candidates[{idx}].changed_files must contain non-empty strings")

        delta_ratio = item["delta_ratio"]
        if not isinstance(delta_ratio, (int, float)):
            raise ValueError(f"candidates[{idx}].delta_ratio must be numeric")
        if delta_ratio < 0 or delta_ratio > 1:
            raise ValueError(f"candidates[{idx}].delta_ratio must be in [0..1]")

        _ = patch_path
        _ = evidence_key

    if len(baseline_commits) != 1:
        raise ValueError("all candidates must share one baseline_commit_sha")


def validate_candidate_evals_payload(payload: dict[str, Any]) -> None:
    _require_exact_keys(payload, CANDIDATE_EVALS_REQUIRED_TOP, "candidate_evals")
    evaluations = payload["evaluations"]
    if not isinstance(evaluations, list):
        raise ValueError("evaluations must be array")
    if not evaluations:
        raise ValueError("evaluations must be non-empty array")

    expected_item_keys = {
        "candidate_id",
        "commit_sha",
        "baseline_commit_sha",
        "isolation_branch",
        "changed_files",
        "per_metric_scores",
        "checks",
        "case_set_hash",
        "case_count",
    }
    seen_ids: set[str] = set()
    seen_branches: set[str] = set()
    baseline_commits: set[str] = set()
    case_hashes: set[str] = set()
    case_counts: set[int] = set()

    for idx, item in enumerate(evaluations):
        if not isinstance(item, dict):
            raise ValueError(f"evaluations[{idx}] must be object")
        _require_exact_keys(item, expected_item_keys, f"evaluations[{idx}]")
        candidate_id = _require_non_empty_string(
            item["candidate_id"], f"evaluations[{idx}].candidate_id"
        )
        branch = _require_non_empty_string(
            item["isolation_branch"], f"evaluations[{idx}].isolation_branch"
        )
        baseline_commit = _require_non_empty_string(
            item["baseline_commit_sha"], f"evaluations[{idx}].baseline_commit_sha"
        )
        _require_non_empty_string(item["commit_sha"], f"evaluations[{idx}].commit_sha")
        case_hash = _require_non_empty_string(
            item["case_set_hash"], f"evaluations[{idx}].case_set_hash"
        )

        if candidate_id in seen_ids:
            raise ValueError(f"duplicate evaluations candidate_id: {candidate_id}")
        seen_ids.add(candidate_id)

        if branch in seen_branches:
            raise ValueError(f"duplicate evaluations isolation_branch: {branch}")
        seen_branches.add(branch)

        baseline_commits.add(baseline_commit)
        case_hashes.add(case_hash)

        changed_files = item["changed_files"]
        if not isinstance(changed_files, list) or not changed_files:
            raise ValueError(f"evaluations[{idx}].changed_files must be non-empty array")
        if not all(isinstance(path, str) and path.strip() for path in changed_files):
            raise ValueError(
                f"evaluations[{idx}].changed_files must contain non-empty strings"
            )

        per_metric_scores = item["per_metric_scores"]
        _validate_score_map(per_metric_scores, f"evaluations[{idx}].per_metric_scores")

        checks = item["checks"]
        if not isinstance(checks, int) or checks < 1:
            raise ValueError(f"evaluations[{idx}].checks must be int >= 1")

        case_count = item["case_count"]
        if not isinstance(case_count, int) or case_count < 1:
            raise ValueError(f"evaluations[{idx}].case_count must be int >= 1")
        case_counts.add(case_count)

    if len(baseline_commits) != 1:
        raise ValueError("all evaluations must share one baseline_commit_sha")
    if len(case_hashes) != 1:
        raise ValueError("all evaluations must share one case_set_hash")
    if len(case_counts) != 1:
        raise ValueError("all evaluations must share one case_count")
