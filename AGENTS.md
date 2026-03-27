# AI Agent Guide
The source of truth lives in `docs/`. Use this file as the table of contents.

## 1) Documentation Map

- [Documentation index](docs/README.md)
- [Plans index](docs/plans/README.md)
- [Development workflow](docs/operations/development.md)
- [Runtime configuration](docs/operations/configuration.md)
- [Evaluation workflow](docs/evals/index.md)
- [Eval artifact management](docs/evals/artifact_management.md)
- [Eval Top-5 leaderboard](docs/evals/leaderboard.md)
- [Eval curation refresh script](eval_framework/curate_relevant.sh)
- [Eval curation freshness guard](eval_framework/assert_curation_fresh.sh)

## 2) Project Scope

This `AGENTS.md` applies to this standalone eval repository:

- Runtime code under `eval_framework/` and `agent/`
- Workflow docs under `docs/evals/*`
- Operations docs under `docs/operations/*`

## 3) Source of Truth Rule

1. Chat context is not durable; repository artifacts are durable.
2. If behavior changed but docs were not updated in `docs/`, the change is incomplete.
3. Root `AGENTS.md` stays short and points to canonical docs.
4. Agreements made with the user (scope, policies, constraints, acceptance criteria) must be persisted in `docs/*` during the same task.
5. Non-trivial work should start with a plan in `docs/plans/active/`.

## 4) High-Level Eval Flow (Non-Technical Requests)

Use this flow for requests like "run evals", "improve prompt", or "fix issue from report".

### Hard Entry Gate (No Direct Edits)

- Do not edit runtime code directly before following eval workflow.
- Explain that behavior fixes are validated through eval runs.
- First action: read `docs/evals/*` and follow that protocol.

### Approval Gate Before Long Evals Loop

- Before first long eval cycle:
  - show extracted problem statement;
  - show metric/case mapping.
- Start long cycle only after explicit confirmation.
- After confirmation, continue via `docs/evals/index.md` canonical loop.
