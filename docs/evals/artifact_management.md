# Eval Artifact Management

This document defines organizational rules for eval artifacts and candidate visibility.

## Purpose

- Keep machine-generated run evidence organized and explainable.
- Keep non-technical users informed about what is stored and why.
- Separate short-lived runtime artifacts from long-lived candidate decisions.

## Canonical Layout

- Runtime artifacts (ephemeral, ignored by git):
  - `eval_framework/artifacts/`
- Curated relevant layer (versioned decision memory):
  - `eval_framework/relevant/manifest.json`
  - `eval_framework/relevant/top5/summaries/*.json`
  - `eval_framework/relevant/top5/patches/*.patch`
- Rolling operational snapshot (not versioned):
  - `eval_framework/relevant/latest/*`

Git tracking policy:

- `eval_framework/artifacts/*` is ignored by `.gitignore` (except `.gitkeep`).
- `eval_framework/relevant/latest/*` is ignored by `.gitignore` (except `.gitkeep`).
- curated `manifest` and `top5` content under `eval_framework/relevant/` is versioned.

## Artifact vs Candidate

Artifact (ephemeral runtime evidence):

- `*.baseline_live_report.json`
- `*.full_log.json`
- `*.candidate_manifest.json`
- `*.operator_candidate_manifest.json`
- `*.applied_patch_evidence.json`
- `*.runner.log`
- `*.runner.pid`
- `candidate_live_runs/*`

Candidate (optimization entity tracked across runs):

- `candidate_id` (`cand-*`)
- patch identity / branch lineage
- metric outcomes and aggregate score
- lifecycle status (`top5`, `archive`, `discarded`)

Candidates are tracked in leaderboard docs, not inferred from random file presence in artifacts directory.

## Automation Commands (Mandatory)

Run these commands from repository root:

1. Before a new eval run (guard check):

```bash
eval_framework/assert_curation_fresh.sh
```

If this fails, refresh curation first.

2. After every completed candidate-comparison run (refresh + cleanup):

```bash
eval_framework/curate_relevant.sh --cleanup
```

3. If cleanup is intentionally deferred:

```bash
eval_framework/curate_relevant.sh
```

## Top-5 Visibility (Mandatory)

Canonical Top-5 file:

- `docs/evals/leaderboard.md`

After each completed candidate-comparison run, update Top-5 with:

1. `candidate_id`
2. `run_id`
3. aggregate score (ranking key)
4. key gains
5. key regressions
6. status

Keep exactly five entries in `top5` status.

## Retention Rules

1. Keep artifacts referenced by:
   - active execution plans in `docs/plans/active/*`
   - `docs/evals/leaderboard.md`
2. Keep current operational troubleshooting minimum:
   - latest baseline run outputs
   - latest completed comparison run outputs
   - active run log/pid
3. Older artifacts not referenced by active plans or leaderboard may be cleaned.
4. Never delete artifacts for an in-progress run.

## Operator Notes (Non-Technical)

- Long eval runs are expected and can take substantial time.
- During long runs, operator-agent must publish periodic health/progress updates.
- Behavior fixes are accepted only when eval evidence confirms improvement.
