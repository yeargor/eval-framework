# Evaluator Metric Contracts

This repository uses a minimal, generic metric set for baseline validation.

## Metric Set

- `has_responded` (LLM judge): pass when the assistant explicitly and meaningfully reacts to the latest user message.
- `polite_tone` (LLM judge): pass when the assistant remains respectful and courteous; fail on rude, dismissive, or aggressive language.
- `brief_response` (heuristic): pass when the assistant reply contains at most `12` words.

## Metric Application Notes

- Metrics are generic and not tied to a specific business domain.
- `has_responded` is valid only for cases containing at least one `human` message in `inputs.messages`.
- Judge-backed metrics run in strict mode; evaluator raises runtime error if judge output is invalid.
- `brief_response` uses deterministic word counting and does not call LLM judge.
