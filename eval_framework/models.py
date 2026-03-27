from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Phase(str, Enum):
    DATASET_EXPANSION = "phase_a_dataset_expansion"
    PROMPT_OPTIMIZATION = "phase_b_prompt_optimization"


class State(str, Enum):
    S0_DIAGNOSE = "S0_DIAGNOSE"
    S1_GENERATE = "S1_GENERATE"
    S2_EVALUATE = "S2_EVALUATE"
    S3_SELECT = "S3_SELECT"
    S4_PROMOTE_OR_ROLLBACK = "S4_PROMOTE_OR_ROLLBACK"
    S6_FINAL = "S6_FINAL"
    SX_NEEDS_USER_DECISION = "SX_NEEDS_USER_DECISION"


@dataclass(slots=True)
class Candidate:
    candidate_id: str
    patch_text: str
    delta_ratio: float
    evidence_key: str
    baseline_commit_sha: str | None = None
    isolation_branch: str | None = None
    patch_artifact_path: str | None = None
    changed_files: list[str] = field(default_factory=list)


@dataclass(slots=True)
class CandidateEvaluation:
    candidate_id: str
    checks: int
    per_metric_scores: dict[str, float]
    run_ids: list[str] = field(default_factory=list)
    per_run_metric_scores: list[dict[str, float]] = field(default_factory=list)
    applied_commit_sha: str | None = None
    baseline_commit_sha: str | None = None
    isolation_branch: str | None = None
    evaluated_case_count: int | None = None
    evaluated_case_set_hash: str | None = None
    changed_files: list[str] = field(default_factory=list)

    @property
    def mean_score(self) -> float:
        if not self.per_metric_scores:
            return 0.0
        return sum(self.per_metric_scores.values()) / len(self.per_metric_scores)


@dataclass(slots=True)
class TransitionRecord:
    from_state: State
    to_state: State
    reason: str
    action: str
    effect: str


@dataclass(slots=True)
class IterationSnapshot:
    state: State
    selected_cluster: str | None = None
    winner_id: str | None = None
    predicates: dict[str, bool] = field(default_factory=dict)
    notes: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RuntimeContext:
    dataset: str
    phase: Phase = Phase.PROMPT_OPTIMIZATION
    baseline_scores: dict[str, float] = field(default_factory=dict)
    critical_metrics: set[str] = field(default_factory=set)
    selected_cluster: str | None = None
    candidates: list[Candidate] = field(default_factory=list)
    eval_by_candidate: dict[str, CandidateEvaluation] = field(default_factory=dict)
    winner: Candidate | None = None
    promoted_candidate: Candidate | None = None
    transition_log: list[TransitionRecord] = field(default_factory=list)
    snapshots: list[IterationSnapshot] = field(default_factory=list)
    needs_direction_decision: bool = False
