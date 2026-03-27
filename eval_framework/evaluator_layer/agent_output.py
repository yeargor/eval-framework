from __future__ import annotations

from typing import Any


def as_payload_dict(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        return payload
    if payload is None:
        return {}

    model_dump = getattr(payload, "model_dump", None)
    if callable(model_dump):
        try:
            dumped = model_dump()
            if isinstance(dumped, dict):
                return dumped
        except Exception:
            pass

    dict_method = getattr(payload, "dict", None)
    if callable(dict_method):
        try:
            dumped = dict_method()
            if isinstance(dumped, dict):
                return dumped
        except Exception:
            pass

    result: dict[str, Any] = {}
    for key in ("message_to_user", "action_type", "area_id", "completeness", "decision"):
        value = getattr(payload, key, None)
        if value is not None:
            result[key] = value
    return result


def extract_message_to_user(payload: Any) -> str:
    data = as_payload_dict(payload)
    if not data:
        return str(payload or "").strip() if isinstance(payload, str) else ""

    direct = data.get("message_to_user")
    if isinstance(direct, str):
        return direct.strip()

    decision = data.get("decision")
    if isinstance(decision, dict):
        return str(decision.get("message_to_user", "") or "").strip()

    return str(getattr(decision, "message_to_user", "") or "").strip()


def extract_action_type(payload: Any) -> str | None:
    data = as_payload_dict(payload)
    value: Any = data.get("action_type")
    if value is None and isinstance(data.get("decision"), dict):
        value = data["decision"].get("action_type")
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"ask", "write"}:
        return normalized
    return None
