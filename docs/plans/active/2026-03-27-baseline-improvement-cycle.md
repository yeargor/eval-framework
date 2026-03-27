# Execution Plan: baseline-improvement-cycle

## Goal

Use the canonical eval workflow to improve the latest failing baseline run and compare scores before vs after.

## Scope

- In scope: baseline artifact review, problem-to-metric mapping, candidate prompt variants (TARGET_PATH only), Phase B comparison run, score comparison summary, doc validation updates.
- Out of scope: evaluator contract changes, runtime architecture changes, non-prompt code edits.

## Affected Files

- `agent/prompt.py`
- `eval_framework/artifacts/*` (generated)
- `docs/plans/active/2026-03-27-baseline-improvement-cycle.md`

## Risks

- Risk: over-constraining prompt could hurt response quality while optimizing brevity.
- Mitigation: run canonical candidate comparison and select by metric evidence, not assumptions.

## Steps

1. [x] Inspect latest baseline artifact and identify failing metrics/cases.
2. [x] Map user request to metric/case framing and request approval for first long run.
3. [x] Create 2-3 isolated candidate patches scoped to `TARGET_PATH`.
4. [x] Run canonical Phase B comparison with operator manifest.
5. [x] Compare baseline vs best candidate scores and summarize evidence.
6. [x] Update this plan with run IDs and outcomes.

## Decisions Log

- 2026-03-27: Use baseline run `20260327-132210` as before-state reference because it is the latest baseline artifact.
- 2026-03-27: Restrict behavior change scope to `agent/prompt.py` (`TARGET_PATH`) per eval workflow contract.
- 2026-03-27: Selected `cand-brief-3` as winner from Phase B run `20260327-133059` based on highest aggregate score and no metric failures across 3 live runs.
- 2026-03-27: Applied winner prompt content to `agent/prompt.py` and validated with post-apply baseline run `20260327-133529`.

## Validation

- Command: `uv run python -m eval_framework.runner --dataset-cases-path eval_framework/cases/examples.json --operator-candidate-manifest-path eval_framework/artifacts/20260327-133040.operator_candidate_manifest.json --output-dir eval_framework/artifacts`
- Result: `run_id=20260327-133059`, `winner=cand-brief-3`, final scores `brief_response=1.0`, `has_responded=0.8333`, `polite_tone=1.0`.
- Command: `uv run python -m eval_framework.runner --dataset-cases-path eval_framework/cases/examples.json --baseline-live-only --threshold 0.8 --output-dir eval_framework/artifacts`
- Result: `run_id=20260327-133529`, `overall_pass=true`, scores `brief_response=1.0`, `has_responded=0.8333`, `polite_tone=1.0`.
