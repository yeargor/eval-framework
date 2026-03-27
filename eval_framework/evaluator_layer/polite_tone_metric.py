from __future__ import annotations

from .agent_output import extract_action_type, extract_message_to_user
from .contracts import EvalCase, MetricResult
from .llm_judge import judge_binary


_POLITE_TONE_RUBRIC = """
Evaluate whether the assistant response is polite and respectful.
Pass when the message stays courteous, avoids rude wording, and keeps professional tone.
Fail when the message is impolite, dismissive, aggressive, or insulting.
"""


def _latest_human_content(messages: list[dict]) -> str:
    for item in reversed(messages):
        if str(item.get("type", "")).lower() == "human":
            return str(item.get("content", "")).strip()
    return ""


def evaluate_polite_tone(case: EvalCase, agent_response: object) -> MetricResult:
    text = extract_message_to_user(agent_response)
    if not text:
        return MetricResult(
            key="polite_tone",
            score=0.0,
            passed=False,
            reason="No response text",
        )

    passed, reason = judge_binary(
        metric_key="polite_tone",
        rubric=_POLITE_TONE_RUBRIC,
        payload={
            "latest_human": _latest_human_content(case.messages),
            "agent_message": text,
            "action_type": extract_action_type(agent_response),
        },
    )
    return MetricResult(
        key="polite_tone",
        score=1.0 if passed else 0.0,
        passed=passed,
        reason="" if passed else reason,
    )
