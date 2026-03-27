from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - fallback for minimal test environments
    def load_dotenv(*_args, **_kwargs):  # type: ignore[no-redef]
        return False

from .contracts import (
    validate_operator_candidate_manifest,
)
from .engine import EvalFrameworkConfig, EvalFrameworkEngine
from .evaluator_layer.agent_output import (
    as_payload_dict,
    extract_action_type,
    extract_message_to_user,
)
from .metric_sources import (
    default_dataset_cases_path,
    load_metric_baseline_from_dataset_cases,
)
from .models import Candidate, CandidateEvaluation, IterationSnapshot, RuntimeContext, State
from .phase_gate import CoverageCase, evaluate_phase_a_coverage
from .reporting import (
    build_decision_packet,
    emit_full_transition_log,
    emit_json,
    emit_markdown,
    is_success_terminal,
    render_decision_markdown,
)

DEFAULT_DATASET = "default"


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_path_from_repo_root(path: str | Path, *, repo_root: Path | None = None) -> Path:
    root = repo_root or _repo_root()
    p = Path(path)
    if not p.is_absolute():
        p = root / p
    return p.resolve()


def _relpath_from_repo_root(path: str | Path, *, repo_root: Path | None = None) -> str:
    root = (repo_root or _repo_root()).resolve()
    abs_path = _resolve_path_from_repo_root(path, repo_root=root)
    rel = os.path.relpath(abs_path, start=root)
    return rel.replace("\\", "/")


def _evaluator_runtime_symbols():
    try:
        from .evaluator_layer.runtime import (
            EVALUATOR_REGISTRY,
            case_text_hash,
            load_cases,
            score_metrics,
        )

        return EVALUATOR_REGISTRY, case_text_hash, load_cases, score_metrics
    except ModuleNotFoundError:
        @dataclass(slots=True)
        class _FallbackEvalCase:
            case_id: str
            input_state: dict[str, Any]
            expected_output: dict[str, Any]
            messages: list[dict[str, Any]]
            applicable_metrics: list[str]

        def _normalize_text(text: str) -> str:
            return " ".join(text.strip().lower().split())

        def _has_human_message(messages: list[dict[str, Any]]) -> bool:
            for item in messages:
                if isinstance(item, dict) and str(item.get("type", "")).lower() == "human":
                    return True
            return False

        def _fallback_load_cases(path: str) -> list[_FallbackEvalCase]:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            cases = payload.get("cases", [])
            result: list[_FallbackEvalCase] = []
            for item in cases:
                if not isinstance(item, dict):
                    continue
                inputs = item.get("inputs", {})
                if not isinstance(inputs, dict):
                    inputs = {}
                outputs = item.get("outputs", {})
                if not isinstance(outputs, dict):
                    outputs = {}
                messages = inputs.get("messages", [])
                if not isinstance(messages, list):
                    messages = []
                applicable_metrics = inputs.get("applicable_metrics", [])
                if not isinstance(applicable_metrics, list):
                    applicable_metrics = []
                applicable_metrics = [m for m in applicable_metrics if isinstance(m, str)]
                case_id = str(item.get("id", ""))
                if "has_responded" in applicable_metrics and not _has_human_message(messages):
                    raise ValueError(
                        f"Case '{case_id}' assigns has_responded but has no human message in inputs.messages"
                    )
                result.append(
                    _FallbackEvalCase(
                        case_id=case_id,
                        input_state=inputs,
                        expected_output=outputs,
                        messages=messages,
                        applicable_metrics=applicable_metrics,
                    )
                )
            return result

        def _fallback_case_text_hash(case: _FallbackEvalCase) -> str:
            parts: list[str] = [json.dumps(case.expected_output, ensure_ascii=False, sort_keys=True)]
            for item in case.messages:
                msg_type = str(item.get("type", "")).strip().lower()
                msg_content = str(item.get("content", "")).strip()
                if msg_type or msg_content:
                    parts.append(f"{msg_type}:{msg_content}")
            payload = _normalize_text(" ".join(parts))
            return hashlib.sha256(payload.encode("utf-8")).hexdigest()

        def _fallback_score_metrics(cases, response_builder, *, metric_keys=None):
            scores_by_metric: dict[str, list[float]] = {}
            for case in cases:
                applicable = set(case.applicable_metrics)
                if metric_keys is not None:
                    applicable &= metric_keys
                if not applicable:
                    continue
                response = response_builder(case)
                for metric in sorted(applicable):
                    evaluator = {
                        "has_responded": lambda _case, _response: type("R", (), {"score": 0.0})(),
                        "polite_tone": lambda _case, _response: type("R", (), {"score": 0.0})(),
                    }.get(metric)
                    if evaluator is None:
                        continue
                    scores_by_metric.setdefault(metric, []).append(float(evaluator(case, response).score))
            return {
                metric: round(sum(values) / len(values), 4)
                for metric, values in scores_by_metric.items()
                if values
            }

        return {}, _fallback_case_text_hash, _fallback_load_cases, _fallback_score_metrics


def _configure_eval_tracing_env() -> None:
    """
    Disable LangSmith/LangChain tracing for eval runs by default.

    Override with EVAL_ENABLE_LANGSMITH_TRACING=true when tracing is explicitly needed.
    """
    if os.getenv("EVAL_ENABLE_LANGSMITH_TRACING", "").strip().lower() in {"1", "true", "yes", "on"}:
        return
    for key in ("LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING", "LANGSMITH_TRACING"):
        os.environ[key] = "false"


def _default_select_cluster(context: RuntimeContext) -> str:
    if context.baseline_scores:
        return min(context.baseline_scores, key=context.baseline_scores.get)
    return "overall_quality"


def _compute_case_set_hash(cases: list[Any]) -> str:
    _, case_text_hash, _, _ = _evaluator_runtime_symbols()
    digest = hashlib.sha256()
    for item in sorted(case_text_hash(case) for case in cases):
        digest.update(item.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _normalize_git_path(path: str) -> str:
    normalized = path.strip().replace("\\", "/")
    if normalized.startswith("./"):
        normalized = normalized[2:]
    while normalized.startswith("/"):
        normalized = normalized[1:]
    if normalized.startswith("ai/"):
        normalized = normalized[len("ai/") :]
    return normalized


def _target_path() -> str:
    try:
        from config import TargetConfig
    except ModuleNotFoundError:
        return "agent/prompt.py"
    return _normalize_git_path(TargetConfig().target_path)


def _git_diff_files(*, baseline_commit_sha: str, candidate_commit_sha: str) -> list[str]:
    service_root = Path(__file__).resolve().parents[1]
    cmd = [
        "git",
        "-C",
        str(service_root),
        "diff",
        "--name-only",
        f"{baseline_commit_sha}...{candidate_commit_sha}",
    ]
    completed = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        error_text = (completed.stderr or completed.stdout).strip()
        raise ValueError(
            "git scope check failed for "
            f"{baseline_commit_sha}...{candidate_commit_sha}: {error_text or 'unknown git error'}"
        )
    return [
        _normalize_git_path(line)
        for line in completed.stdout.splitlines()
        if line.strip()
    ]


def _assert_candidate_prompt_scope(
    *, candidate_id: str, baseline_commit_sha: str, candidate_commit_sha: str
) -> None:
    changed_files = _git_diff_files(
        baseline_commit_sha=baseline_commit_sha,
        candidate_commit_sha=candidate_commit_sha,
    )
    if not changed_files:
        raise ValueError(
            f"candidate '{candidate_id}' has no changes in git diff "
            f"between commits {baseline_commit_sha}...{candidate_commit_sha}"
        )
    target_path = _target_path()
    if target_path not in changed_files:
        raise ValueError(
            f"candidate '{candidate_id}' must modify TARGET_PATH={target_path}"
        )
    outside_target = [path for path in changed_files if path != target_path]
    if outside_target:
        sample = ", ".join(outside_target[:5])
        if len(outside_target) > 5:
            sample = f"{sample}, ..."
        raise ValueError(
            f"candidate '{candidate_id}' modifies files outside TARGET_PATH={target_path}: {sample}"
        )


def _load_case_inputs_by_id(cases_path: str) -> dict[str, dict[str, Any]]:
    payload = json.loads(Path(cases_path).read_text(encoding="utf-8"))
    cases = payload.get("cases", [])
    result: dict[str, dict[str, Any]] = {}
    for item in cases:
        if not isinstance(item, dict):
            continue
        case_id = str(item.get("id", "")).strip()
        inputs = item.get("inputs", {})
        if not case_id or not isinstance(inputs, dict):
            continue
        result[case_id] = inputs
    return result


async def _default_live_response_provider(case_inputs: dict[str, Any]) -> dict[str, Any] | str:
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    from agent.runtime import run_agent_turn

    result = as_payload_dict(await run_agent_turn(case_inputs))
    message = extract_message_to_user(result)
    return {
        "message_to_user": message,
        **_extract_decision_metadata(result),
    }


def _extract_decision_metadata(decision_payload: Any) -> dict[str, str | None]:
    action_type = extract_action_type(decision_payload)
    area_id = None
    completeness = None

    nested: Any = decision_payload
    if isinstance(decision_payload, dict):
        nested = decision_payload.get("decision", decision_payload)
    elif hasattr(decision_payload, "decision"):
        nested = getattr(decision_payload, "decision", None)

    if isinstance(nested, dict):
        nested_action_type = _normalize_action_type(nested.get("action_type"))
        if nested_action_type is not None:
            action_type = nested_action_type
        else:
            nested_completeness = _normalize_optional_str(nested.get("completeness"))
            if nested_completeness:
                action_type = "write"
            elif _normalize_optional_str(nested.get("message_to_user")) or _normalize_optional_str(nested.get("area_id")):
                action_type = "ask"
        area_id = _normalize_optional_str(nested.get("area_id"))
        completeness = _normalize_optional_str(nested.get("completeness"))
    elif nested is not None:
        completeness = _normalize_optional_str(getattr(nested, "completeness", None))
        area_id = _normalize_optional_str(getattr(nested, "area_id", None))
        nested_action_type = _normalize_action_type(getattr(nested, "action_type", None))
        has_msg = bool(_normalize_optional_str(getattr(nested, "message_to_user", None)))
        if nested_action_type is not None:
            action_type = nested_action_type
        elif completeness:
            action_type = "write"
        elif has_msg or area_id:
            action_type = "ask"

    return {
        "action_type": action_type,
        "area_id": area_id,
        "completeness": completeness,
    }


def _normalize_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_action_type(value: Any) -> str | None:
    normalized = _normalize_optional_str(value)
    if normalized is None:
        return None
    lowered = normalized.lower()
    if lowered in {"ask", "write"}:
        return lowered
    return None


async def run_baseline_live_diagnostics(
    *,
    dataset: str,
    output_dir: str,
    dataset_cases_path: str | None,
    threshold: float = 0.8,
    response_provider: Callable[[dict[str, Any]], Awaitable[Any]] | None = None,
) -> dict[str, Any]:
    evaluator_registry, _, load_cases, score_metrics = _evaluator_runtime_symbols()
    repo_root = _repo_root()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    artifacts_root = Path(output_dir).resolve()
    artifacts_root.mkdir(parents=True, exist_ok=True)

    cases_path = dataset_cases_path or str(default_dataset_cases_path())
    eval_cases = load_cases(cases_path)
    case_inputs = _load_case_inputs_by_id(cases_path)
    provider = response_provider or _default_live_response_provider

    responses_by_case: dict[str, Any] = {}
    for case in eval_cases:
        inputs = case_inputs.get(case.case_id, {})
        responses_by_case[case.case_id] = _normalize_provider_output(await provider(inputs))

    metric_scores = score_metrics(
        eval_cases,
        response_builder=lambda case: responses_by_case.get(case.case_id, ""),
    )
    failing_metrics = sorted(
        metric for metric, score in metric_scores.items() if score < threshold
    )
    overall_pass = bool(metric_scores) and not failing_metrics

    per_case_failures: list[dict[str, Any]] = []
    for case in eval_cases:
        response = responses_by_case.get(case.case_id, "")
        failed_metrics_for_case: list[str] = []
        for metric in sorted(case.applicable_metrics):
            evaluator = evaluator_registry.get(metric)
            if evaluator is None:
                continue
            score = evaluator(case, response).score
            if score < threshold:
                failed_metrics_for_case.append(metric)
        if failed_metrics_for_case:
            per_case_failures.append(
                {
                    "case_id": case.case_id,
                    "failed_metrics": failed_metrics_for_case,
                    "response_excerpt": extract_message_to_user(response)[:240],
                }
            )

    report = {
        "run_id": run_id,
        "dataset": dataset,
        "mode": "baseline_live_diagnostics",
        "threshold": threshold,
        "overall_pass": overall_pass,
        "failing_metrics": failing_metrics,
        "per_metric_scores": metric_scores,
        "per_case_failures": per_case_failures,
        "dataset_cases_path": _relpath_from_repo_root(cases_path, repo_root=repo_root),
        "case_count": len(eval_cases),
    }
    report_path = artifacts_root / f"{run_id}.baseline_live_report.json"
    emit_json(report_path, report)
    return {
        "dataset": dataset,
        "run_id": run_id,
        "mode": "baseline_live_diagnostics",
        "overall_pass": overall_pass,
        "threshold": threshold,
        "failing_metrics": failing_metrics,
        "report_json": _relpath_from_repo_root(report_path, repo_root=repo_root),
    }


def _normalize_provider_output(payload: Any) -> Any:
    if isinstance(payload, str):
        return payload.strip()
    payload_map = as_payload_dict(payload)
    if payload_map:
        normalized = dict(payload_map)
        if "message_to_user" in normalized:
            normalized["message_to_user"] = str(
                normalized.get("message_to_user") or ""
            ).strip()
        return normalized
    if payload is None:
        return ""
    return str(payload).strip()


def _load_operator_candidates(
    *, manifest_path: str, max_delta_ratio: float
) -> list[Candidate]:
    repo_root = _repo_root()
    payload = json.loads(_resolve_path_from_repo_root(manifest_path, repo_root=repo_root).read_text(encoding="utf-8"))
    validate_operator_candidate_manifest(payload)
    candidates: list[Candidate] = []
    for row in payload["candidates"]:
        patch_artifact_path = _resolve_path_from_repo_root(
            str(row["patch_artifact_path"]),
            repo_root=repo_root,
        )
        if not patch_artifact_path.exists() or not patch_artifact_path.is_file():
            raise ValueError(
                f"candidate '{row['candidate_id']}' patch artifact not found: {patch_artifact_path}"
            )
        patch_text = patch_artifact_path.read_text(encoding="utf-8")
        if not patch_text.strip():
            raise ValueError(f"candidate '{row['candidate_id']}' patch artifact is empty")
        delta_ratio = float(row["delta_ratio"])
        if delta_ratio > max_delta_ratio:
            raise ValueError(
                f"candidate '{row['candidate_id']}' delta_ratio={delta_ratio:.4f} exceeds {max_delta_ratio:.4f}"
            )
        candidates.append(
            Candidate(
                candidate_id=row["candidate_id"],
                patch_text=patch_text,
                delta_ratio=delta_ratio,
                evidence_key=row["evidence_key"],
                baseline_commit_sha=row["baseline_commit_sha"],
                isolation_branch=row["isolation_branch"],
                patch_artifact_path=_relpath_from_repo_root(patch_artifact_path, repo_root=repo_root),
                changed_files=list(row["changed_files"]),
            )
        )
    return candidates


def _run_git(repo: Path, args: list[str], *, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-C", str(repo), *args]
    completed = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and completed.returncode != 0:
        error_text = (completed.stderr or completed.stdout).strip()
        raise ValueError(f"git command failed: {' '.join(cmd)}: {error_text or 'unknown git error'}")
    return completed


def _resolve_candidate_worktree(
    *,
    candidate: Candidate,
    repo_root: Path,
) -> tuple[Path, str, str]:
    if not candidate.baseline_commit_sha:
        raise ValueError(f"candidate '{candidate.candidate_id}' baseline_commit_sha is required")
    tmp_root = Path(tempfile.mkdtemp(prefix=f"eval-candidate-{candidate.candidate_id.lower()}-"))
    source_mode = "patch_fallback"
    commit_sha = candidate.baseline_commit_sha

    branch = (candidate.isolation_branch or "").strip()
    if branch:
        branch_probe = _run_git(
            repo_root,
            ["rev-parse", "--verify", f"{branch}^{{commit}}"],
            check=False,
        )
        if branch_probe.returncode == 0:
            source_mode = "isolation_branch"
            commit_sha = branch_probe.stdout.strip()
            _run_git(repo_root, ["worktree", "add", "--detach", str(tmp_root), branch])
            return tmp_root, source_mode, commit_sha

    _run_git(repo_root, ["worktree", "add", "--detach", str(tmp_root), candidate.baseline_commit_sha])
    patch_path = _resolve_path_from_repo_root(candidate.patch_artifact_path or "", repo_root=repo_root)
    if not patch_path.exists() or not patch_path.is_file():
        raise ValueError(
            f"candidate '{candidate.candidate_id}' patch artifact not found for fallback mode: {patch_path}"
        )
    _run_git(tmp_root, ["apply", "--check", str(patch_path)], cwd=tmp_root)
    _run_git(tmp_root, ["apply", str(patch_path)], cwd=tmp_root)
    return tmp_root, source_mode, commit_sha


def _remove_candidate_worktree(repo_root: Path, worktree_root: Path) -> None:
    _run_git(repo_root, ["worktree", "remove", "--force", str(worktree_root)], check=False)
    if worktree_root.exists():
        for _ in range(8):
            try:
                if worktree_root.is_dir():
                    for sub in sorted(worktree_root.rglob("*"), reverse=True):
                        if sub.is_file() or sub.is_symlink():
                            sub.unlink(missing_ok=True)
                        elif sub.is_dir():
                            sub.rmdir()
                    worktree_root.rmdir()
                break
            except OSError:
                time.sleep(0.05)


def _assert_prompt_scope_from_worktree(candidate_id: str, worktree_root: Path) -> list[str]:
    completed = subprocess.run(
        ["git", "-C", str(worktree_root), "diff", "--name-only"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        error_text = (completed.stderr or completed.stdout).strip()
        raise ValueError(
            f"candidate '{candidate_id}' scope check failed in fallback mode: {error_text or 'unknown git error'}"
        )
    changed_files = [_normalize_git_path(line) for line in completed.stdout.splitlines() if line.strip()]
    if not changed_files:
        raise ValueError(f"candidate '{candidate_id}' has no changes in fallback mode")
    target_path = _target_path()
    if target_path not in changed_files:
        raise ValueError(
            f"candidate '{candidate_id}' must modify TARGET_PATH={target_path} in fallback mode"
        )
    outside_target = [path for path in changed_files if path != target_path]
    if outside_target:
        sample = ", ".join(outside_target[:5])
        if len(outside_target) > 5:
            sample = f"{sample}, ..."
        raise ValueError(
            f"candidate '{candidate_id}' modifies files outside TARGET_PATH={target_path}: {sample}"
        )
    return changed_files


def _run_candidate_baseline_live(
    *,
    candidate_ai_root: Path,
    dataset_cases_path: str,
    output_dir: Path,
    threshold: float,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "eval_framework.runner",
            "--dataset-cases-path",
            dataset_cases_path,
            "--baseline-live-only",
            "--threshold",
            str(threshold),
            "--output-dir",
            str(output_dir),
        ],
        cwd=str(candidate_ai_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        error_text = (completed.stderr or completed.stdout).strip()
        raise ValueError(
            "candidate live run failed: "
            f"candidate_root={candidate_ai_root} error={error_text or 'unknown runner error'}"
        )
    try:
        return json.loads(completed.stdout.strip())
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"candidate live run returned non-json output: {completed.stdout[-300:]!r}"
        ) from exc


def _aggregate_worst_run_scores(per_run_scores: list[dict[str, float]]) -> dict[str, float]:
    if not per_run_scores:
        return {}
    metrics = {metric for item in per_run_scores for metric in item}
    return {
        metric: min(run_scores.get(metric, 0.0) for run_scores in per_run_scores)
        for metric in sorted(metrics)
    }


def _coverage_cases_from_eval_cases(cases) -> list[CoverageCase]:
    _, case_text_hash, _, _ = _evaluator_runtime_symbols()
    rows: list[CoverageCase] = []
    for case in cases:
        context_key = case.case_id
        text_hash = case_text_hash(case)
        for metric in case.applicable_metrics:
            rows.append(
                CoverageCase(metric=metric, context_key=context_key, text_hash=text_hash)
            )
    return rows


async def _evaluate_candidate_live(
    *,
    context: RuntimeContext,
    candidate: Candidate,
    dataset: str,
    dataset_cases_path: str,
    checks: int,
    expected_case_count: int,
    expected_case_set_hash: str,
    artifacts_root: Path,
    min_interval_ms: int,
    threshold: float,
) -> CandidateEvaluation:
    _, _, load_cases, _ = _evaluator_runtime_symbols()
    repo_root = _repo_root()
    worktree_root: Path | None = None
    run_ids: list[str] = []
    per_run_scores: list[dict[str, float]] = []
    changed_files = list(candidate.changed_files)
    commit_sha: str | None = None
    source_mode = "unknown"
    try:
        worktree_root, source_mode, commit_sha = _resolve_candidate_worktree(
            candidate=candidate,
            repo_root=repo_root,
        )
        if source_mode == "isolation_branch":
            _assert_candidate_prompt_scope(
                candidate_id=candidate.candidate_id,
                baseline_commit_sha=candidate.baseline_commit_sha or "",
                candidate_commit_sha=commit_sha,
            )
        else:
            changed_files = _assert_prompt_scope_from_worktree(
                candidate_id=candidate.candidate_id,
                worktree_root=worktree_root,
            )
        candidate_ai_root = worktree_root / "ai"
        if not candidate_ai_root.exists():
            candidate_ai_root = worktree_root
        candidate_out_root = artifacts_root / "candidate_live_runs" / candidate.candidate_id
        for run_idx in range(checks):
            payload = await asyncio.to_thread(
                _run_candidate_baseline_live,
                candidate_ai_root=candidate_ai_root,
                dataset_cases_path=dataset_cases_path,
                output_dir=candidate_out_root / f"run_{run_idx + 1}",
                threshold=threshold,
            )
            report_json = payload.get("report_json")
            if not isinstance(report_json, str) or not report_json.strip():
                raise ValueError(
                    f"candidate '{candidate.candidate_id}' run {run_idx + 1} did not produce report_json"
                )
            report_path = _resolve_path_from_repo_root(report_json, repo_root=candidate_ai_root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            case_count = int(report.get("case_count", 0))
            if case_count != expected_case_count:
                raise ValueError(
                    f"candidate '{candidate.candidate_id}' case_count mismatch: "
                    f"expected={expected_case_count} got={case_count}"
                )
            report_cases_path = str(report.get("dataset_cases_path", "")).strip()
            if not report_cases_path:
                raise ValueError(
                    f"candidate '{candidate.candidate_id}' run {run_idx + 1} did not provide dataset_cases_path"
                )
            run_case_set_hash = _compute_case_set_hash(
                load_cases(str(_resolve_path_from_repo_root(report_cases_path, repo_root=candidate_ai_root)))
            )
            if run_case_set_hash != expected_case_set_hash:
                raise ValueError(
                    f"candidate '{candidate.candidate_id}' case_set_hash mismatch: "
                    f"expected={expected_case_set_hash} got={run_case_set_hash}"
                )
            run_scores_raw = report.get("per_metric_scores", {})
            if not isinstance(run_scores_raw, dict) or not run_scores_raw:
                raise ValueError(
                    f"candidate '{candidate.candidate_id}' run {run_idx + 1} has empty per_metric_scores"
                )
            run_scores = {str(metric): float(score) for metric, score in run_scores_raw.items()}
            per_run_scores.append(run_scores)
            run_ids.append(str(report.get("run_id", f"run-{run_idx + 1}")))

            worst_scores = _aggregate_worst_run_scores(per_run_scores)
            critical = context.critical_metrics or set(worst_scores.keys())
            redline_reachable = all(
                worst_scores.get(metric, 0.0) >= threshold for metric in critical
            )
            # Fail-fast: once worst-run redline cannot pass, remaining runs are redundant.
            if not redline_reachable:
                break
            if min_interval_ms > 0 and run_idx + 1 < checks:
                await asyncio.sleep(min_interval_ms / 1000.0)
    finally:
        if worktree_root is not None:
            _remove_candidate_worktree(repo_root, worktree_root)

    return CandidateEvaluation(
        candidate_id=candidate.candidate_id,
        checks=len(per_run_scores),
        per_metric_scores=_aggregate_worst_run_scores(per_run_scores),
        run_ids=run_ids,
        per_run_metric_scores=per_run_scores,
        applied_commit_sha=commit_sha,
        baseline_commit_sha=candidate.baseline_commit_sha,
        isolation_branch=candidate.isolation_branch,
        evaluated_case_count=expected_case_count,
        evaluated_case_set_hash=expected_case_set_hash,
        changed_files=changed_files,
    )


def _build_runtime(
    *,
    dataset: str,
    baseline_scores: dict[str, float] | None,
    dataset_cases_path: str,
    critical_policy: str,
    candidates: list[Candidate],
    expected_case_count: int,
    expected_case_set_hash: str,
    artifacts_root: Path,
    candidate_min_interval_ms: int,
    threshold: float,
) -> tuple[
    RuntimeContext,
    EvalFrameworkEngine,
    EvalFrameworkConfig,
    dict[str, Candidate],
]:
    config = EvalFrameworkConfig(redline_threshold=threshold)
    initial_scores = baseline_scores or {"overall_quality": 0.80, "completeness": 0.82}
    if critical_policy == "all":
        critical_metrics = set(initial_scores.keys())
    elif critical_policy == "failing":
        critical_metrics = {
            key for key, value in initial_scores.items() if value < config.redline_threshold
        } or set(initial_scores.keys())
    else:
        raise ValueError(f"Unsupported critical policy: {critical_policy}")

    context = RuntimeContext(
        dataset=dataset,
        baseline_scores=initial_scores,
        critical_metrics=critical_metrics,
    )
    context.snapshots.append(
        IterationSnapshot(
            state=State.S0_DIAGNOSE,
            notes={"baseline_scores": dict(context.baseline_scores)},
        )
    )

    candidate_catalog = {item.candidate_id: item for item in candidates}

    def generate_candidates(_: RuntimeContext) -> list[Candidate]:
        return [candidate_catalog[key] for key in sorted(candidate_catalog)]

    async def evaluate_candidate(
        runtime_context: RuntimeContext, candidate: Candidate, checks: int
    ) -> CandidateEvaluation:
        return await _evaluate_candidate_live(
            context=runtime_context,
            candidate=candidate,
            dataset=dataset,
            dataset_cases_path=dataset_cases_path,
            checks=checks,
            expected_case_count=expected_case_count,
            expected_case_set_hash=expected_case_set_hash,
            artifacts_root=artifacts_root,
            min_interval_ms=candidate_min_interval_ms,
            threshold=config.redline_threshold,
        )

    engine = EvalFrameworkEngine(
        config=config,
        select_cluster=_default_select_cluster,
        generate_candidates=generate_candidates,
        evaluate_candidate=evaluate_candidate,
    )
    return context, engine, config, candidate_catalog


def _resolve_active_plan_path(repo_root: Path) -> Path | None:
    explicit = os.getenv("EVAL_ACTIVE_PLAN_PATH", "").strip()
    if explicit:
        candidate = Path(explicit)
        if not candidate.is_absolute():
            candidate = (repo_root / candidate).resolve()
        if candidate.exists() and candidate.is_file():
            return candidate
        return None

    active_dir = repo_root / "ai" / "docs" / "plans" / "active"
    if not active_dir.exists():
        return None
    plan_files = [path for path in active_dir.glob("*.md") if path.name != "_template.md"]
    if not plan_files:
        return None
    return max(plan_files, key=lambda path: path.stat().st_mtime)


def _section_lines(lines: list[str], section_title: str) -> list[str]:
    header = f"## {section_title}".strip().lower()
    start_idx: int | None = None
    for idx, line in enumerate(lines):
        if line.strip().lower() == header:
            start_idx = idx + 1
            break
    if start_idx is None:
        return []
    collected: list[str] = []
    for line in lines[start_idx:]:
        if line.strip().startswith("## "):
            break
        collected.append(line.rstrip("\n"))
    return collected


def _build_needs_user_decision_summary(*, context: RuntimeContext, full_log_path: str) -> dict[str, Any]:
    last_transition = context.transition_log[-1] if context.transition_log else None
    repo_root = _repo_root()
    active_plan_path = _resolve_active_plan_path(repo_root)

    summary: dict[str, Any] = {
        "reason": last_transition.reason if last_transition else "unknown",
        "final_state": last_transition.to_state.value if last_transition else None,
        "requested_user_action": (
            "Review summary extracted from active plan and choose direction for next eval iteration."
        ),
        "links": {"full_log": full_log_path},
    }

    if active_plan_path is None:
        summary["active_plan_path"] = None
        summary["active_plan"] = {
            "goal": None,
            "last_decision": None,
            "next_open_step": None,
        }
        return summary

    lines = active_plan_path.read_text(encoding="utf-8").splitlines()
    goal_lines = [line.strip() for line in _section_lines(lines, "Goal") if line.strip()]
    decision_lines = [
        line.strip() for line in _section_lines(lines, "Decisions Log") if line.strip().startswith("- ")
    ]
    step_lines = [line.strip() for line in _section_lines(lines, "Steps") if line.strip()]
    next_open_step = next((line for line in step_lines if "[ ]" in line), None)

    summary["active_plan_path"] = _relpath_from_repo_root(active_plan_path, repo_root=repo_root)
    summary["active_plan"] = {
        "goal": goal_lines[0] if goal_lines else None,
        "last_decision": decision_lines[-1] if decision_lines else None,
        "next_open_step": next_open_step,
    }
    return summary


async def run_dry_session(
    *,
    dataset: str,
    output_dir: str,
    dataset_cases_path: str | None,
    critical_policy: str,
    operator_candidate_manifest_path: str | None = None,
    candidate_min_interval_ms: int = 0,
    threshold: float = 0.8,
) -> dict:
    _, _, load_cases, _ = _evaluator_runtime_symbols()
    repo_root = _repo_root()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    artifacts_root = Path(output_dir).resolve()
    artifacts_root.mkdir(parents=True, exist_ok=True)

    baseline_scores: dict[str, float] | None = None
    baseline_source: str | None = None
    cases_path = dataset_cases_path or str(default_dataset_cases_path())
    baseline = load_metric_baseline_from_dataset_cases(cases_path)
    baseline_scores = baseline.scores
    baseline_source = _relpath_from_repo_root(baseline.source_path, repo_root=repo_root)

    evaluator_cases = load_cases(cases_path)
    coverage_cases = _coverage_cases_from_eval_cases(evaluator_cases)
    coverage = evaluate_phase_a_coverage(cases=coverage_cases)
    phase_b_ready = coverage.can_enter_phase_b
    expected_case_count = len(evaluator_cases)
    expected_case_set_hash = _compute_case_set_hash(evaluator_cases)

    candidates: list[Candidate] = []
    if phase_b_ready:
        if not operator_candidate_manifest_path:
            raise ValueError(
                "Phase B requires --operator-candidate-manifest-path (2-3 isolated candidates)."
            )
        candidates = _load_operator_candidates(
            manifest_path=operator_candidate_manifest_path,
            max_delta_ratio=EvalFrameworkConfig().max_delta_ratio,
        )

    context, engine, runtime_config, candidate_catalog = _build_runtime(
        dataset=dataset,
        baseline_scores=baseline_scores,
        dataset_cases_path=cases_path,
        critical_policy=critical_policy,
        candidates=candidates,
        expected_case_count=expected_case_count,
        expected_case_set_hash=expected_case_set_hash,
        artifacts_root=artifacts_root,
        candidate_min_interval_ms=candidate_min_interval_ms,
        threshold=threshold,
    )
    if not phase_b_ready:
        context.needs_direction_decision = True

    result = await engine.run(context)
    full_log_path = artifacts_root / f"{run_id}.full_log.json"
    emit_full_transition_log(full_log_path, result)

    candidate_manifest_path = artifacts_root / f"{run_id}.candidate_manifest.json"
    emit_json(
        candidate_manifest_path,
        {
            "run_id": run_id,
            "candidate_manifest_source": (
                _relpath_from_repo_root(operator_candidate_manifest_path, repo_root=repo_root)
                if operator_candidate_manifest_path
                else None
            ),
            "phase_b_policy": {
                "candidate_width": {"min": runtime_config.candidate_min, "max": runtime_config.candidate_max},
                "same_baseline_isolation": True,
                "full_case_set_required": True,
                "candidate_live_runs": runtime_config.candidate_live_runs,
                "aggregation": "worst_run_per_metric",
                "fail_fast": True,
            },
            "expected_case_set_hash": expected_case_set_hash,
            "expected_case_count": expected_case_count,
            "candidates": [
                {
                    "candidate_id": candidate.candidate_id,
                    "patch_artifact_path": (
                        _relpath_from_repo_root(candidate.patch_artifact_path, repo_root=repo_root)
                        if candidate.patch_artifact_path
                        else None
                    ),
                    "changed_files": candidate.changed_files,
                    "evidence_key": candidate.evidence_key,
                    "delta_ratio": candidate.delta_ratio,
                    "baseline_commit_sha": candidate.baseline_commit_sha,
                    "isolation_branch": candidate.isolation_branch,
                }
                for candidate in sorted(
                    candidate_catalog.values(),
                    key=lambda item: item.candidate_id,
                )
            ],
        },
    )

    applied_rows = [
        {
            "candidate_id": eval_result.candidate_id,
            "commit_sha": eval_result.applied_commit_sha,
            "baseline_commit_sha": eval_result.baseline_commit_sha,
            "isolation_branch": eval_result.isolation_branch,
            "changed_files": eval_result.changed_files,
            "checks": eval_result.checks,
            "run_ids": eval_result.run_ids,
            "per_run_metric_scores": eval_result.per_run_metric_scores,
            "aggregator": "worst_run_per_metric",
            "case_count": eval_result.evaluated_case_count,
            "case_set_hash": eval_result.evaluated_case_set_hash,
        }
        for eval_result in result.eval_by_candidate.values()
        if eval_result.applied_commit_sha
    ]
    applied_evidence_path: str | None = None
    if applied_rows:
        applied_path = artifacts_root / f"{run_id}.applied_patch_evidence.json"
        emit_json(applied_path, {"run_id": run_id, "applied": applied_rows})
        applied_evidence_path = _relpath_from_repo_root(applied_path, repo_root=repo_root)

    if is_success_terminal(result):
        markdown_path = artifacts_root / f"{run_id}.decision_packet.md"
        packet = build_decision_packet(
            run_id=run_id,
            context=result,
            config=runtime_config,
            run_ids=[run_id],
            report_path=_relpath_from_repo_root(markdown_path, repo_root=repo_root),
            full_log_path=_relpath_from_repo_root(full_log_path, repo_root=repo_root),
            artifacts_path=_relpath_from_repo_root(artifacts_root, repo_root=repo_root),
        )
        markdown = render_decision_markdown(
            packet=packet,
            context=result,
            risks=["Evaluator redesign is out of current scope."],
        )
        json_path = artifacts_root / f"{run_id}.decision_packet.json"
        emit_json(json_path, packet)
        emit_markdown(markdown_path, markdown)
        payload = {
            "dataset": result.dataset,
            "run_id": run_id,
            "runner_mode": "canonical_live",
            "baseline_source": baseline_source,
            "final_state": result.transition_log[-1].to_state.value if result.transition_log else None,
            "packet_json": _relpath_from_repo_root(json_path, repo_root=repo_root),
            "packet_markdown": _relpath_from_repo_root(markdown_path, repo_root=repo_root),
            "full_log": _relpath_from_repo_root(full_log_path, repo_root=repo_root),
            "candidate_manifest_json": _relpath_from_repo_root(candidate_manifest_path, repo_root=repo_root),
            "applied_patch_evidence_json": applied_evidence_path,
        }
    elif result.transition_log and result.transition_log[-1].to_state == State.SX_NEEDS_USER_DECISION:
        needs_user_decision = _build_needs_user_decision_summary(
            full_log_path=_relpath_from_repo_root(full_log_path, repo_root=repo_root),
            context=result,
        )
        payload = {
            "dataset": result.dataset,
            "run_id": run_id,
            "runner_mode": "canonical_live",
            "baseline_source": baseline_source,
            "final_state": result.transition_log[-1].to_state.value if result.transition_log else None,
            "needs_user_decision": needs_user_decision,
            "full_log": _relpath_from_repo_root(full_log_path, repo_root=repo_root),
            "phase_a_coverage_ok": coverage.can_enter_phase_b,
            "candidate_manifest_json": _relpath_from_repo_root(candidate_manifest_path, repo_root=repo_root),
            "applied_patch_evidence_json": applied_evidence_path,
        }
    else:
        payload = {
            "dataset": result.dataset,
            "run_id": run_id,
            "runner_mode": "canonical_live",
            "baseline_source": baseline_source,
            "final_state": result.transition_log[-1].to_state.value if result.transition_log else None,
            "full_log": _relpath_from_repo_root(full_log_path, repo_root=repo_root),
            "phase_a_coverage_ok": coverage.can_enter_phase_b,
            "non_terminal": True,
            "candidate_manifest_json": _relpath_from_repo_root(candidate_manifest_path, repo_root=repo_root),
            "applied_patch_evidence_json": applied_evidence_path,
        }
    return payload


def main() -> None:
    load_dotenv()
    _configure_eval_tracing_env()
    parser = argparse.ArgumentParser(
        description="Canonical runner for new eval framework FSM."
    )
    parser.add_argument(
        "--output-dir",
        default="eval_framework/artifacts",
        help="Directory for emitted packet and transition artifacts.",
    )
    parser.add_argument(
        "--dataset-cases-path",
        default=None,
        help="Path to dataset cases JSON (examples.json).",
    )
    parser.add_argument(
        "--critical-policy",
        choices=["all", "failing"],
        default="all",
        help="How to build critical metric set from baseline scores.",
    )
    parser.add_argument(
        "--operator-candidate-manifest-path",
        default=None,
        help=(
            "Path to operator-generated candidate manifest JSON with 2-3 isolated candidates "
            "(candidate_id, patch_artifact_path, changed_files, evidence_key, delta_ratio, "
            "baseline_commit_sha, isolation_branch). Required when Phase A gate passes."
        ),
    )
    parser.add_argument(
        "--candidate-min-interval-ms",
        type=int,
        default=int(os.getenv("EVAL_CANDIDATE_MIN_INTERVAL_MS", "0")),
        help=(
            "Optional pause between repeated candidate live runs (ms). "
            "Used as request-rate safety control; 0 disables pacing."
        ),
    )
    parser.add_argument(
        "--baseline-live-only",
        action="store_true",
        help=(
            "Run only baseline live diagnostics against current TARGET_PATH agent prompt on full case set, "
            "emit baseline report, and exit without candidate comparison."
        ),
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.8,
        help="Pass threshold for baseline live diagnostics.",
    )
    args = parser.parse_args()

    if args.baseline_live_only:
        payload = asyncio.run(
            run_baseline_live_diagnostics(
                dataset=DEFAULT_DATASET,
                output_dir=args.output_dir,
                dataset_cases_path=args.dataset_cases_path,
                threshold=args.threshold,
            )
        )
    else:
        payload = asyncio.run(
            run_dry_session(
                dataset=DEFAULT_DATASET,
                output_dir=args.output_dir,
                dataset_cases_path=args.dataset_cases_path,
                critical_policy=args.critical_policy,
                operator_candidate_manifest_path=args.operator_candidate_manifest_path,
                candidate_min_interval_ms=args.candidate_min_interval_ms,
                threshold=args.threshold,
            )
        )
    print(json.dumps(payload, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
