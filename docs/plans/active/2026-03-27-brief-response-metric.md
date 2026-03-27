# Execution Plan: brief-response-metric

## Goal

Add a new natural metric that current agent behavior fails, then confirm failure via baseline run.

## Scope

- In scope: evaluator metric implementation, metric wiring, dataset metric assignment, docs update, baseline verification.
- Out of scope: prompt optimization loop, candidate generation, runtime architecture changes.

## Affected Files

- `eval_framework/evaluator_layer/brief_response_metric.py`
- `eval_framework/evaluator_layer/runtime.py`
- `eval_framework/cases/examples.json`
- `docs/evals/metrics.md`

## Risks

- Risk: metric can be too strict and look artificial.
- Mitigation: keep criterion human-readable and common (`brief response`), document threshold explicitly.

## Steps

1. [x] Define metric contract for brief response.
2. [x] Implement evaluator and register metric.
3. [x] Assign metric to baseline cases.
4. [x] Update docs metric contract.
5. [x] Run baseline and capture score.

## Decisions Log

- 2026-03-27: Added `brief_response` with fixed max word count (`<=12`) to create a clear failing baseline on current prompt behavior.

## Validation

- Command: `uv run python -m eval_framework.runner --dataset-cases-path eval_framework/cases/examples.json --baseline-live-only --threshold 0.8 --output-dir eval_framework/artifacts`
- Result: `run_id=20260327-132210`, `overall_pass=false`, `brief_response=0.0`, `failing_metrics=[brief_response]`.
