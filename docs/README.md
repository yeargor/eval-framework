# Docs Index

This directory is the knowledge base for the standalone eval framework.

## Documentation Precedence

1. User-aligned agreements recorded in relevant active plans (`docs/plans/active/*`) for in-flight work.

## Sections

- [Plans](plans/README.md)
- [Operations](operations/development.md)
- [Configuration](operations/configuration.md)
- [Evaluations](evals/index.md)

# Knowledge Maintenance and Delivery Process

## Knowledge Storage Protocol

### 1) Classify Knowledge Before Writing

- `Navigation`: where to find information.
- `Contract/Policy`: stable rules and boundaries.
- `Workflow`: operational usage protocol and commands.
- `Execution History`: task-local decisions and implementation timeline.
- `Runtime Evidence`: machine-produced run artifacts.

### 2) Store Each Class in Its Canonical Layer

- `Navigation` -> `AGENTS.md`, `docs/README.md`.
- `Contract/Policy` -> `docs/README.md`, `docs/evals/index.md`.
- `Workflow` -> `docs/evals/index.md`, `docs/operations/*`.
- `Execution History` -> `docs/plans/active/*`, `docs/plans/completed/*`.
- `Runtime Evidence` -> `eval_framework/artifacts/*`.

### 3) Do Not Mix Layers

- High-level docs must not contain backlog items, run IDs, rollback logs, or implementation status streams.
- Durable policy/workflow docs must not contain task history.
- Plans must not replace workflow/policy docs; they record task execution context only.
- Artifacts are evidence, not policy source-of-truth.

### 4) Documentation Update Protocol (Per Task)

1. Classify the new information (`Contract`, `Workflow`, `History`, `Evidence`).
2. Update the canonical layer for that class.
3. Update navigation links if entrypoints changed.
4. Remove duplicated or conflicting statements from neighboring docs.
5. Validate links and anchors.
6. Consider the task incomplete until docs are synchronized.
