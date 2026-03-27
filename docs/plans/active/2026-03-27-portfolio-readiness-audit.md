# Execution Plan: 2026-03-27-portfolio-readiness-audit

## Goal

Assess whether the repository is safe and clean enough for public portfolio sharing, with a focus on confidentiality and presentation readiness.

## Scope

- In scope:
  - Secret/credential exposure checks in tracked files and git history.
  - Personal data and metadata checks in repository assets.
  - Public-facing repo hygiene checks (ignore rules, licensing presence, tracked local artifacts).
- Out of scope:
  - Runtime behavior changes.
  - Long eval cycles and metric tuning.

## Affected Files

- `docs/plans/active/2026-03-27-portfolio-readiness-audit.md`

## Risks

- Risk: Hidden sensitive data may exist in binary metadata.
- Mitigation: Inspect image binaries/strings and flag non-obvious embedded author fields.

- Risk: Local secrets may be accidentally committed later.
- Mitigation: Verify ignore rules and recommend hardening (`.idea/` ignore, pre-commit secret scanning).

## Steps

1. [x] Inspect repo state and tracked/untracked artifacts.
2. [x] Run text-based secret/PII scans across repository files.
3. [x] Check git history for obvious secret patterns and tracked sensitive files.
4. [x] Inspect image/binary assets for embedded metadata leaks.
5. [x] Summarize portfolio readiness findings and remediation checklist.

## Decisions Log

- 2026-03-27: Perform a non-invasive audit first (no runtime edits) to avoid changing product behavior while evaluating confidentiality posture.
- 2026-03-27: Record audit context in `docs/plans/active` to keep repository history durable and aligned with project documentation policy.
- 2026-03-27: Use `yeargor` as public attribution handle in `LICENSE` and commit history for portfolio-facing identity consistency.

## Validation

- Command: `rg -n --hidden --glob '!.git' -e '(?i)(api[_-]?key|token|secret|password|BEGIN [A-Z ]*PRIVATE KEY|ghp_|AKIA)' .`
- Result: No explicit secret values found in tracked text files; only expected variable names and docs references.

- Command: `git log --all --name-only --pretty=format: | rg '^\\.env$|^\\.env\\.local$|^id_rsa$|^\\.npmrc$|^\\.pypirc$'`
- Result: No sensitive dotfiles found in commit history.

- Command: `strings sources/img.png | rg '(?i)author|yahor|senkevich'`
- Result: Embedded author metadata detected in `sources/img.png` (`pdf:Author` field).

- Command: manual visual check of `sources/img.png` and `sources/img_1.png`
- Result: `sources/img.png` includes visible local username in terminal output (`yahor yahor`).

- Command: `strings sources/img.png | rg '(?i)author|yahor|senkevich|xmp|rdf|pdf:Author'`
- Result: No embedded author/XMP metadata remains after image rewrite.

- Command: `git check-ignore -v .idea/vcs.xml .env .env.local .env.example`
- Result: `.idea/*`, `.env`, and `.env.local` are ignored; `.env.example` remains trackable by explicit exception.

- Command: `git rm -r --cached .idea`
- Result: IDE files removed from version control index while kept locally.

- Command: `git filter-branch --env-filter '...' -- --all`
- Result: all reachable commits rewritten with `author/committer = yeargor <yeargor@users.noreply.github.com>`.
