from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable

from .guards import compile_guard, evaluate_guard
from .models import (
    Candidate,
    CandidateEvaluation,
    IterationSnapshot,
    RuntimeContext,
    State,
    TransitionRecord,
)
from .novelty import NoveltyMemory


GenerateCandidatesFn = Callable[[RuntimeContext], list[Candidate]]
EvaluateCandidateFn = Callable[[RuntimeContext, Candidate, int], Awaitable[CandidateEvaluation]]
SelectClusterFn = Callable[[RuntimeContext], str]


@dataclass(slots=True)
class EvalFrameworkConfig:
    redline_threshold: float = 0.80
    candidate_min: int = 2
    candidate_max: int = 3
    candidate_live_runs: int = 3
    max_delta_ratio: float = 0.15


class EvalFrameworkEngine:
    def __init__(
        self,
        *,
        config: EvalFrameworkConfig | None = None,
        select_cluster: SelectClusterFn,
        generate_candidates: GenerateCandidatesFn,
        evaluate_candidate: EvaluateCandidateFn,
        novelty_memory: NoveltyMemory | None = None,
    ) -> None:
        self.config = config or EvalFrameworkConfig()
        self.select_cluster = select_cluster
        self.generate_candidates = generate_candidates
        self.evaluate_candidate = evaluate_candidate
        self.novelty_memory = novelty_memory or NoveltyMemory()
        self._winner_guard = compile_guard("redline_ok && non_regression && winner_exists")

    async def run(self, context: RuntimeContext, *, max_cycles: int = 50) -> RuntimeContext:
        state = State.S0_DIAGNOSE
        cycles = 0
        while cycles < max_cycles:
            cycles += 1
            if context.needs_direction_decision:
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.SX_NEEDS_USER_DECISION,
                    reason="needs_direction_decision=true",
                    action="pause_and_prepare_decision_packet",
                    effect="await_human_direction_choice",
                )
                break

            if state == State.S0_DIAGNOSE:
                context.selected_cluster = self.select_cluster(context)
                context.snapshots.append(
                    IterationSnapshot(
                        state=state,
                        selected_cluster=context.selected_cluster,
                    )
                )
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.S1_GENERATE,
                    reason="diagnosis_completed",
                    action="select_weak_metric_cluster",
                    effect=f"cluster={context.selected_cluster}",
                )
                continue

            if state == State.S1_GENERATE:
                generated = self.generate_candidates(context)
                if len(generated) < self.config.candidate_min or len(generated) > self.config.candidate_max:
                    raise ValueError(
                        f"candidate width must be {self.config.candidate_min}-{self.config.candidate_max}"
                    )

                filtered: list[Candidate] = []
                for candidate in generated:
                    if abs(candidate.delta_ratio) > self.config.max_delta_ratio:
                        continue
                    signature = f"{context.selected_cluster}|{candidate.patch_text.strip()}"
                    if self.novelty_memory.is_novel(signature, candidate.evidence_key):
                        filtered.append(candidate)
                context.candidates = filtered
                context.snapshots.append(
                    IterationSnapshot(
                        state=state,
                        selected_cluster=context.selected_cluster,
                        notes={"generated": len(generated), "accepted": len(filtered)},
                    )
                )
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.S2_EVALUATE,
                    reason="candidate_set_prepared",
                    action="apply_novelty_and_size_guard",
                    effect=f"accepted_candidates={len(context.candidates)}",
                )
                continue

            if state == State.S2_EVALUATE:
                context.eval_by_candidate = await self._evaluate_candidate_set(context=context)
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.S3_SELECT,
                    reason="candidate_evaluation_completed",
                    action="sequential_live_eval",
                    effect=f"evaluated={len(context.eval_by_candidate)}",
                )
                continue

            if state == State.S3_SELECT:
                winner, predicates = self._select_winner(context)
                context.winner = winner
                context.snapshots.append(
                    IterationSnapshot(
                        state=state,
                        selected_cluster=context.selected_cluster,
                        winner_id=winner.candidate_id if winner else None,
                        predicates=predicates,
                    )
                )
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.S4_PROMOTE_OR_ROLLBACK,
                    reason="selection_completed",
                    action="apply_guard_dsl_selection",
                    effect=f"winner={winner.candidate_id if winner else '-'}",
                )
                continue

            if state == State.S4_PROMOTE_OR_ROLLBACK:
                if context.winner is None:
                    state = self._transition(
                        context=context,
                        from_state=state,
                        to_state=State.SX_NEEDS_USER_DECISION,
                        reason="no_promotable_winner",
                        action="pause_and_prepare_decision_packet",
                        effect="await_next_generation_candidates",
                    )
                    break

                eval_result = context.eval_by_candidate[context.winner.candidate_id]
                context.baseline_scores = dict(eval_result.per_metric_scores)
                context.promoted_candidate = context.winner
                context.snapshots.append(
                    IterationSnapshot(
                        state=state,
                        selected_cluster=context.selected_cluster,
                        winner_id=context.promoted_candidate.candidate_id,
                        notes={
                            "applied_commit_sha": eval_result.applied_commit_sha,
                            "changed_files": eval_result.changed_files,
                            "live_runs_executed": eval_result.checks,
                            "run_ids": eval_result.run_ids,
                        },
                    )
                )
                state = self._transition(
                    context=context,
                    from_state=state,
                    to_state=State.S6_FINAL,
                    reason="promotion_successful",
                    action="promote_winner_to_baseline_and_finalize",
                    effect=f"promoted={context.promoted_candidate.candidate_id}",
                )
                break

            if state in (State.S6_FINAL, State.SX_NEEDS_USER_DECISION):
                break

            raise RuntimeError(f"Unhandled state: {state}")

        return context

    async def _evaluate_candidate_set(self, *, context: RuntimeContext) -> dict[str, CandidateEvaluation]:
        if not context.candidates:
            return {}
        result: dict[str, CandidateEvaluation] = {}
        for candidate in context.candidates:
            evaluated = await self.evaluate_candidate(
                context,
                candidate,
                self.config.candidate_live_runs,
            )
            result[evaluated.candidate_id] = evaluated
        return result

    def _select_winner(
        self, context: RuntimeContext
    ) -> tuple[Candidate | None, dict[str, bool]]:
        if not context.candidates or not context.eval_by_candidate:
            return None, self._base_predicates(context=context, winner_exists=False)

        ranking = sorted(
            context.candidates,
            key=lambda cand: (
                self.eval_by_candidate_score(context, cand.candidate_id),
                -abs(cand.delta_ratio),
            ),
            reverse=True,
        )
        proposed = ranking[0]
        eval_result = context.eval_by_candidate[proposed.candidate_id]
        predicates = self._base_predicates(
            context=context,
            winner_exists=True,
            candidate_eval=eval_result,
        )
        if evaluate_guard(self._winner_guard, predicates):
            return proposed, predicates
        return None, predicates

    def eval_by_candidate_score(self, context: RuntimeContext, candidate_id: str) -> float:
        return context.eval_by_candidate[candidate_id].mean_score

    def _base_predicates(
        self,
        *,
        context: RuntimeContext,
        winner_exists: bool,
        candidate_eval: CandidateEvaluation | None = None,
    ) -> dict[str, bool]:
        if candidate_eval is None:
            return {
                "redline_ok": False,
                "non_regression": False,
                "winner_exists": winner_exists,
            }
        critical = context.critical_metrics or set(candidate_eval.per_metric_scores.keys())
        redline_ok = all(
            candidate_eval.per_metric_scores.get(metric, 0.0) >= self.config.redline_threshold
            for metric in critical
        )
        non_regression = all(
            candidate_eval.per_metric_scores.get(metric, 0.0)
            >= context.baseline_scores.get(metric, 0.0)
            for metric in context.baseline_scores
        )
        return {
            "redline_ok": redline_ok,
            "non_regression": non_regression,
            "winner_exists": winner_exists,
        }

    def _transition(
        self,
        *,
        context: RuntimeContext,
        from_state: State,
        to_state: State,
        reason: str,
        action: str,
        effect: str,
    ) -> State:
        context.transition_log.append(
            TransitionRecord(
                from_state=from_state,
                to_state=to_state,
                reason=reason,
                action=action,
                effect=effect,
            )
        )
        return to_state
