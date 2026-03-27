from __future__ import annotations

from .agent_output import extract_action_type, extract_message_to_user
from .contracts import EvalCase, MetricResult
from .llm_judge import judge_binary


_HAS_RESPONDED_RUBRIC = """
Evaluate whether the agent explicitly and meaningfully reacts to the latest user message.
Pass only when the response acknowledges the user's latest intent/problem and stays tied to that content.
Fail when the message is generic topic switching, ignores the latest user input, or has no meaningful reaction.
"""


def _latest_human_content(messages: list[dict]) -> str:
    for item in reversed(messages):
        if str(item.get("type", "")).lower() == "human":
            return str(item.get("content", "")).strip()
    return ""


def evaluate_has_responded(case: EvalCase, agent_response: object) -> MetricResult:
    latest_human = _latest_human_content(case.messages)
    if not latest_human:
        return MetricResult(
            key="has_responded",
            score=1.0,
            passed=True,
            reason="",
        )

    action_type = extract_action_type(agent_response)
    if action_type == "write":
        return MetricResult(
            key="has_responded",
            score=0.0,
            passed=False,
            reason="Write action used in text-response acknowledgement metric",
        )

    response_text = extract_message_to_user(agent_response)
    if not response_text:
        return MetricResult(
            key="has_responded",
            score=0.0,
            passed=False,
            reason="No response text for latest user message",
        )

    passed, reason = judge_binary(
        metric_key="has_responded",
        rubric=_HAS_RESPONDED_RUBRIC,
        payload={
            "latest_human": latest_human,
            "agent_message": response_text,
            "action_type": action_type,
        },
    )
    return MetricResult(
        key="has_responded",
        score=1.0 if passed else 0.0,
        passed=passed,
        reason="" if passed else reason,
    )
