from __future__ import annotations


class NoveltyMemory:
    """Blocks near-duplicate failed ideas unless evidence key changes."""

    def __init__(self) -> None:
        self._seen: dict[str, set[str]] = {}

    def is_novel(self, signature: str, evidence_key: str) -> bool:
        seen_evidence = self._seen.get(signature, set())
        return evidence_key not in seen_evidence

    def mark_failed(self, signature: str, evidence_key: str) -> None:
        self._seen.setdefault(signature, set()).add(evidence_key)

