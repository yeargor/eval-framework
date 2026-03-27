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
3. [ ] Create 2-3 isolated candidate patches scoped to `TARGET_PATH`.
4. [ ] Run canonical Phase B comparison with operator manifest.
5. [ ] Compare baseline vs best candidate scores and summarize evidence.
6. [ ] Update this plan with run IDs and outcomes.

## Decisions Log

- 2026-03-27: Use baseline run `20260327-132210` as before-state reference because it is the latest baseline artifact.
- 2026-03-27: Restrict behavior change scope to `agent/prompt.py` (`TARGET_PATH`) per eval workflow contract.

## Validation

- Command: `uv run python -m eval_framework.runner --dataset-cases-path eval_framework/cases/examples.json --operator-candidate-manifest-path <generated_manifest> --output-dir eval_framework/artifacts`
- Result: pending.
