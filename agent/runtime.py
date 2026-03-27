from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent.llm import create_llm
from agent.models import AgentResponse
from agent.prompt import SYSTEM_PROMPT


_llm = create_llm()


def _as_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = str(item.get("text", "") or "").strip()
                if text:
                    parts.append(text)
            else:
                text = str(item).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts).strip()
    return str(content or "").strip()


def _to_langchain_messages(state: dict[str, Any]) -> list[Any]:
    messages: list[Any] = [SystemMessage(content=SYSTEM_PROMPT)]
    raw_messages = state.get("messages", [])
    if not isinstance(raw_messages, list):
        raw_messages = []

    for row in raw_messages:
        if not isinstance(row, dict):
            continue
        msg_type = str(row.get("type", "")).strip().lower()
        content = str(row.get("content", "") or "").strip()
        if not content:
            continue
        if msg_type == "human":
            messages.append(HumanMessage(content=content))
        else:
            messages.append(AIMessage(content=content))
    return messages


async def run_agent_turn(state: dict[str, Any]) -> AgentResponse:
    response = await _llm.ainvoke(_to_langchain_messages(state))
    message = _as_text(getattr(response, "content", response))
    return AgentResponse(message_to_user=message, action_type="ask")


async def run_agent_turn_with_status(
    state: dict[str, Any],
    on_status: Callable[[str], None] | None = None,
) -> AgentResponse:
    if on_status:
        on_status("thinking")
    response = await _llm.ainvoke(_to_langchain_messages(state))
    message = _as_text(getattr(response, "content", response))
    return AgentResponse(message_to_user=message, action_type="ask")
