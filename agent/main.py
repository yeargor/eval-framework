from __future__ import annotations

import asyncio
from typing import Any

from agent.runtime import run_agent_turn_with_status


async def _status_spinner(status: dict[str, str], stop: asyncio.Event) -> None:
    dots = 0
    while not stop.is_set():
        dots = (dots % 3) + 1
        line = f"\r[{status['value']}]{'.' * dots}{' ' * (3 - dots)}"
        print(line, end="", flush=True)
        await asyncio.sleep(0.35)
    print("\r" + (" " * 120) + "\r", end="", flush=True)


def _payload_to_text(payload: Any) -> str:
    if isinstance(payload, dict):
        return str(payload.get("message_to_user", "") or "").strip()
    model_dump = getattr(payload, "model_dump", None)
    if callable(model_dump):
        dumped = model_dump()
        if isinstance(dumped, dict):
            return str(dumped.get("message_to_user", "") or "").strip()
    return str(getattr(payload, "message_to_user", "") or "").strip()


async def _chat_loop() -> None:
    history: list[dict[str, str]] = []
    print("HITL chat started. Type 'exit' to stop.")
    while True:
        try:
            user_text = (await asyncio.to_thread(input, "you> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return
        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit"}:
            print("bye")
            return

        history.append({"type": "human", "content": user_text})

        status = {"value": "thinking"}

        def on_status(value: str) -> None:
            status["value"] = value

        stop = asyncio.Event()
        spinner_task = asyncio.create_task(_status_spinner(status, stop))
        try:
            payload = await run_agent_turn_with_status({"messages": history}, on_status=on_status)
        finally:
            stop.set()
            await spinner_task

        reply = _payload_to_text(payload)
        print(f"agent> {reply}")
        history.append({"type": "ai", "content": reply})


def main() -> None:
    asyncio.run(_chat_loop())


if __name__ == "__main__":
    main()
