# Plans Index

Plans are first-class delivery artifacts for this eval repository.

## Rules

1. Non-trivial work should start with a plan in `active/`.
2. When finished, move plan to `completed/` and keep validation notes.
3. If work is deferred, log it in `tech-debt-tracker.md`.
4. Completed plans are historical context; they do not override current active decisions.

## Execution Plans

Use lightweight plan artifacts for non-trivial tasks.

Recommended structure:

- `docs/plans/active/<task-name>.md`
- `docs/plans/completed/<task-name>.md`
- `docs/plans/tech-debt-tracker.md`

Template to follow:

- [docs/plans/active/_template.md](active/_template.md)

## Debt Tracking

Track debt explicitly in `tech-debt-tracker.md` with:

1. Debt item.
2. Impact.
3. Owning area (`agent`, `eval`, `docs`, `tooling`).
4. Trigger to pay it down (feature, refactor, incident, or cadence).
