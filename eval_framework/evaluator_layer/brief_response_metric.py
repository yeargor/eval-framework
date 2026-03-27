from __future__ import annotations

import re

from .agent_output import extract_message_to_user
from .contracts import EvalCase, MetricResult


_MAX_WORDS = 12
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)?")


def _word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def evaluate_brief_response(case: EvalCase, agent_response: object) -> MetricResult:
    del case  # metric depends only on response brevity
    text = extract_message_to_user(agent_response)
    if not text:
        return MetricResult(
            key="brief_response",
            score=0.0,
            passed=False,
            reason="No response text",
        )

    words = _word_count(text)
    passed = words <= _MAX_WORDS
    return MetricResult(
        key="brief_response",
        score=1.0 if passed else 0.0,
        passed=passed,
        reason="" if passed else f"Response too long: {words} words (max {_MAX_WORDS})",
    )
