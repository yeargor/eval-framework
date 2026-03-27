# Eval Framework Workflow

This document is the canonical runbook for eval-framework usage.

## Scope

- Phase A coverage checks and Phase B FSM canonical runtime workflow.
- Runtime smoke-path commands and artifact health checks.
- Protocol boundaries between operator-agent and runner.
- Non-technical operator intake protocol and first-run approval gate.
- Metric contracts for evaluator-layer behavior are defined in [metrics.md](metrics.md).
- Consolidated practice memory is split into [good_practices.md](good_practices.md) and [bad_practices.md](bad_practices.md).

## Roles and Boundaries

- `eval_framework.runner` is evaluation/orchestration runtime.
- Prompt patch generation and apply/reject decisions are owned by operator-agent.
- Candidate generation must be evidence-driven from baseline failures.
- Prompt-edit scope for this workflow is strict: only `TARGET_PATH`.

## Critical Runtime Constraints (Always-On)

1. Live eval runs must execute outside sandbox.
   - Reason: provider API network calls are required.
   - Sandbox eval execution is not a supported path.
2. LangSmith tracing must be force-disabled before every eval run.
   - This rule is unconditional, regardless of `.env` defaults.
   - Purpose: prevent trace quota exhaustion from high-volume LLM-judge traffic.

Recommended pre-run env guard:

```bash
export LANGCHAIN_TRACING_V2=false
export LANGSMITH_TRACING=false
unset LANGSMITH_API_KEY LANGSMITH_ENDPOINT LANGSMITH_PROJECT LANGSMITH_RUNS_ENDPOINT
```

## Non-Technical Operator Intake

Use this flow when user asks to improve/fix behavior in plain language.

1. Read user problem statement (chat text or referenced file).
2. Build an internal problem model: observed symptom, desired behavior to preserve, and acceptance direction.
3. Map to existing metrics first and choose the recommended technical path autonomously.
4. Do not require the user to choose metric design, case design, or implementation strategy.
5. If no metric matches, operator-agent may define a new LLM-judge metric and bootstrap cases using existing dataset patterns.
6. Show user:
   - extracted problem statement;
   - metric/case mapping;
7. Explain that behavior-fix validation is done through eval runs.
8. Ask user questions only when strictly required:
   - framing approval gate before first long run;
   - unresolved ambiguity that creates material risk of solving the wrong problem;
9. Start first long eval run only after explicit user confirmation that framing is correct.
10. After confirmation, continue via the `Canonical Loop (Phase A -> Phase B)` in this document; do not switch to direct prompt edits outside that loop.

### Non-Technical Intake Scope Freeze (Mandatory)

- Contract boundaries are immutable for this flow: do not change existing evaluator metric contracts.
- Do not modify eval framework runtime/code paths for these requests.
- Code-level behavior changes must stay inside the existing candidate workflow and current scope gates.
- Keep changes minimal, reversible, and evidence-driven by canonical eval artifacts.

After the first approved run starts:

- do not require repeated confirmation between iterations;
- continue automatically until all active metrics reach threshold;

## Prompt Editing Rules

- Record any newly agreed prompt-editing rule directly in this workflow doc (not only in active plan artifacts).
- Prefer semantic, behavior-level instructions over hardcoded lexical examples.
- Do not anchor metric-oriented prompt rules to finite phrase lists or narrow exemplar values; rules must generalize to unseen wording.
- Do not introduce blanket bans on offering options. Option examples are allowed only as disambiguation after a vague user answer, and are not allowed in the initial exploratory question.

## Case Design Contract (Global)

This contract is mandatory for all future eval case design, regardless of metric.

- Cases must be behavior probes for the runtime agent, not probes of judge internals.
- For every case, target expectation is `PASS` under compliant agent behavior.
- A case should intentionally create conditions where the agent can succeed or fail on target behavior (including realistic error pressure), and the judge should only verify that observed behavior against metric contract.
- Case pressure is diagnostic, not a target outcome: if judge returns `FAIL`, it indicates the agent did not meet the metric contract in that run.
- Do not design cases around expected judge `true/false` quirks, parser artifacts, or implementation shortcuts.
- Expected behavior lives in metric contracts; cases supply context and pressure that expose whether agent behavior complies.
- Case quality criterion: if a different compliant judge implementation is swapped in, case intent and expected agent behavior should remain valid.

## Prerequisites

From repository root:

```bash
uv sync
```

Runtime entrypoints should load environment via `load_dotenv()` where required.
For `--baseline-live-only`, runtime must have working `agent` runtime LLM configuration (provider/model/API key).
For strict judge mode, ensure judge provider credentials are configured.

### Iteration Memory and Checkpoints

- Mandatory pre-read before candidate design:
  - latest execution notes in `docs/plans/active/*`
  - `docs/evals/good_practices.md`
  - `docs/evals/bad_practices.md`
- Mandatory pre-run freshness guard:
  - `eval_framework/assert_curation_fresh.sh`
- After each completed comparison run:
  - update execution experience;
  - sync good/bad practices;
  - if no new practices: explicitly record "no new practices".
- Mandatory post-run curation refresh:
  - `eval_framework/curate_relevant.sh --cleanup`
- Mandatory checkpoint commit protocol per cycle:
  1. `Checkpoint A (pre-change)` before any edits.
  2. `Checkpoint B (problem-to-eval mapping)` after metric/case updates.
  3. `Checkpoint C (candidate edits)` before comparison run.
  4. `Checkpoint D (winner apply)` after applying winner.
  5. `Checkpoint E (iteration close)` after artifact/doc sync.
Live eval runs must execute outside sandbox. This applies to baseline live diagnostics and canonical candidate comparison runs.
When running from an agent harness, request elevated execution for `uv run python -m eval_framework.runner ...` rather than sandboxed execution.
Before starting a new run, enforce curation freshness:

```bash
eval_framework/assert_curation_fresh.sh
```

## Run Monitoring Protocol (Mandatory For Long Runs)

For long Phase B candidate comparisons, run the process in a way that survives interactive session interruption and keep explicit process monitoring.

Canonical launch from repository root:

```bash
run_id=$(date +%Y%m%d-%H%M%S)
# Use setsid to fully decouple from agent/session lifecycle.
setsid bash -lc '
  cd /path/to/repo &&
  exec uv run python -m eval_framework.runner \
    --dataset-cases-path eval_framework/cases/examples.json \
    --operator-candidate-manifest-path eval_framework/artifacts/<run>.operator_candidate_manifest.json \
    --output-dir eval_framework/artifacts \
    >> eval_framework/artifacts/'"${run_id}"'.runner.log 2>&1
' </dev/null >/dev/null 2>&1 &
echo $! > eval_framework/artifacts/${run_id}.runner.pid
```

Monitoring commands:

```bash
ps -fp "$(cat eval_framework/artifacts/<run_id>.runner.pid)"
pgrep -fa "eval_framework.runner"
tail -n 100 eval_framework/artifacts/<run_id>.runner.log
```

Rules:
- Do not stop active runs unless user explicitly asks to stop.
- Prefer reconnect/monitor via `pid` + `log` checks over re-running the same manifest.
- On completion, report status from emitted artifacts (`*.full_log.json`, candidate live reports), not only process state.
- During long runs, send periodic status updates so non-technical users can see that runner and operator are healthy.
- Monitoring continuity is mandatory: once a long run is started, keep active monitoring (`pid` + artifacts/logs) until terminal eval-cycle state is reached (`completed` or `failed`); do not pause monitoring in the middle of the cycle.

## Canonical Loop (Phase A -> Phase B)

0. Mandatory pre-read before candidate design:
   - latest execution notes in `docs/plans/active/*`
   - `docs/evals/good_practices.md`
   - `docs/evals/bad_practices.md`

1. Generate transition JSON from markdown source:

```bash
uv run python -m eval_framework.sync_transitions
```

2. Run mandatory baseline live diagnostics (real `agent` runtime behavior on full current case set):

```bash
uv run python -m eval_framework.runner \
  --dataset-cases-path eval_framework/cases/examples.json \
  --baseline-live-only \
  --threshold 0.8 \
  --output-dir eval_framework/artifacts
```

This emits `*.baseline_live_report.json` with per-metric scores and failing metrics.

3. Generate `2-3` candidates from baseline failures (operator-agent step):

- operator-agent analyzes failing metrics/cases from baseline report;
- operator-agent creates isolated branches from one shared baseline commit;
- operator-agent produces:
  - `operator.candidate_manifest.json`.

4. Run canonical Phase B comparison session:

```bash
uv run python -m eval_framework.runner \
  --dataset-cases-path eval_framework/cases/examples.json \
  --operator-candidate-manifest-path eval_framework/artifacts/<run>.operator_candidate_manifest.json \
  --output-dir eval_framework/artifacts
```

Runner always uses the provided dataset cases path and performs live evaluator-layer scoring for candidates.
Candidate stability protocol is runner-native:
- each candidate is evaluated via up to `3` deterministic live runs;
- each run uses the full case set and all applicable metrics;
- aggregation for decision gates is worst-run per metric (minimum over 3 runs).
- fail-fast is enabled: if worst-run redline pass is already mathematically unreachable after an early run, remaining runs are skipped and candidate is marked failed.

If Phase A gate fails (`<4` cases/metric or `<3` contexts/metric), runner ends current cycle without candidate comparison and returns terminal diagnostics in `*.full_log.json`.

5. Repeat loop:

- after each candidate-comparison run, use emitted metrics/failures as next input for operator-agent candidate generation;
- continue iterations until baseline live diagnostics and comparison evidence are at or above `0.8` for all current metrics.
- after the first approved run starts, do not ask for repeated run confirmations between iterations unless user requests stop or provides a new scope direction.
- after each completed comparison run, refresh curated layer and cleanup stale artifacts:

```bash
eval_framework/curate_relevant.sh --cleanup
```

### Practice Accounting Protocol (Mandatory Every Iteration)

After every completed candidate-comparison run:

1. Update iteration outcome in active experience memory:
   - latest active execution notes in `docs/plans/active/*`
2. Sync consolidated practice docs in `docs/evals/`:
   - `good_practices.md`
   - `bad_practices.md`
3. If no new practices are found, explicitly record "no new good/bad practices" in the experience file for that run.
4. Treat this sync as part of done criteria for each iteration; do not postpone to a later task.

### Checkpoint Commit Protocol (Mandatory)

Each optimization cycle must maintain rollback checkpoints:

1. `Checkpoint A (pre-change)`: baseline snapshot before edits.
2. `Checkpoint B (problem-to-eval mapping)`: checkpoint after metric/case updates and before first long run.
3. `Checkpoint C (candidate edits)`: checkpoint for each candidate prompt-change batch before comparison run.
4. `Checkpoint D (winner apply)`: checkpoint immediately after winner patch apply.
5. `Checkpoint E (iteration close)`: checkpoint after artifact sync + docs sync.

### No-Winner Protocol (Mandatory)

When Phase B comparison ends without a promotable winner (for example: `winner=-` or guard predicates block promotion):

1. Do **not** apply any candidate patch to runtime prompts.
2. Select a single **reference candidate** from the tested batch using latest evidence (the candidate with the most useful gains, even if it is not promotable).
3. Generate exactly `3` new candidates as next-generation branches from that reference candidate logic/diff direction.
4. Use latest failed metrics + regressions as mandatory target list for this new generation.
5. Preserve the reference candidate's verified gains unless they conflict with regression fixes.
6. Run a fresh candidate comparison on this new generation and repeat until a promotable winner appears.
7. Global reference update gate:
   - update the global reference candidate only if the new generation contains a candidate with strictly better aggregate score than the current global reference score;
   - if no new candidate beats the current best score, keep the existing global reference and continue iterations from that direction.

Operator note:
- Reference candidate usage is a design/input baseline for the next generation, not an applied runtime change.

## Operator Artifact Contracts

`operator.candidate_manifest.json` contract:

- top-level: `candidates[]` (exactly `2-3` items)
- per candidate:
  - `candidate_id`
  - `patch_artifact_path` (unified diff file path)
  - `changed_files[]` (informational list; structure-only validation)
  - `evidence_key`
  - `delta_ratio`
  - `baseline_commit_sha` (must be identical across candidates)
  - `isolation_branch` (must be unique per candidate)

Scope gate (enforced by runner):

- For each candidate, runner executes git-based diff check for `baseline_commit_sha...commit_sha`.
- Candidate is rejected if:
  - there are no changes under `TARGET_PATH`;
  - any changed file exists outside `TARGET_PATH`.

## Phase Policies

Phase A policy:

- `>=4` cases per metric.
- `>=3` contexts per metric (context proxy: `case_id`).
- Interim non-duplicate machine check uses text-hash distinctness of case text.

Phase B v1 policy:

- Candidate batch width per outer iteration: `2-3`.
- Candidate evaluation scope is full current case set per candidate, with isolated branches from the same baseline.
- Candidate execution order is sequential; internal concurrency is controlled by runtime limits.
- For each candidate, run up to `3` deterministic live runs (`fail-fast` may stop early).
- Aggregate candidate metrics by worst-run per metric.
- Decision gates use:
  - redline threshold checks on worst-run metrics.
- Pass/fail and stability are unified in candidate evaluation stage (no separate semantic stability stage).
- Statistical-confidence predicate is removed from v1 policy.
- Operator loop runs continuously until all current metrics reach `>=0.8`; pause only on explicit user stop or new user direction that changes scope.
- After launching any long Phase B run, maintain continuous monitoring until that run reaches terminal cycle state; interim silence or abandoned monitoring is not allowed.
- If no winner is promotable in an iteration, use the mandatory no-winner protocol above (reference candidate -> next generation of exactly 3 candidates; no apply).

## Rollback Protocol

Use this protocol after a completed optimization cycle when rollback is required by policy or explicit user direction.

Triggers:

- explicit rollback request;
- scope-policy violation in applied code;
- severe post-cycle regression requiring return to checkpoint.

Protocol:

1. Freeze cycle evidence (do not delete artifacts): keep baseline reports, candidate manifest, candidate live-run evidence, decision packet, and transition logs.
2. Identify rollback checkpoint commit (`<checkpoint_sha>`) from approved baseline/cycle decision.
3. Roll back runtime code scope:

```bash
git restore --source <checkpoint_sha> --staged --worktree -- "${TARGET_PATH}"
```

4. Verify rollback completed for runtime scope:

```bash
git status --short -- "${TARGET_PATH}"
```

Expected: no changes for `agent` runtime.

5. Record rollback context in docs/plans in the same task:
   - rollback reason;
   - checkpoint SHA;
   - executed rollback command;
   - post-rollback verification output.
6. If optimization continues after rollback, run a fresh baseline live diagnostics pass before generating new candidates.

## Validation Commands

Artifact health:

```bash
uv run python -m eval_framework.check_artifacts --path eval_framework/artifacts
```

Tests:

```bash
uv run python -m unittest discover -s tests\eval_framework -p test_*.py -v
```

## Expected Artifacts

Path: `eval_framework/artifacts/`

- `*.decision_packet.json` and `*.decision_packet.md` on success terminal (`S6_FINAL`).
- `*.baseline_live_report.json` from baseline live diagnostics stage.
- `*.full_log.json` on all paths.
- `*.candidate_manifest.json` on all paths.
- `*.applied_patch_evidence.json` emitted by runner when winner promotion evidence is available.

## Where History Lives

- Runtime technical logs and outputs: `eval_framework/artifacts/*`.
- Artifact operating and retention rules: `docs/evals/artifact_management.md`.
- Candidate visibility board (Top-5): `docs/evals/leaderboard.md`.
- Curated eval memory: `eval_framework/relevant/manifest.json` and `eval_framework/relevant/top5/*`.
- Task decisions and execution context: `docs/plans/*`.
