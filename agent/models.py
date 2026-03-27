from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class AgentResponse(BaseModel):
    message_to_user: str
    action_type: Literal["ask", "write"] = "ask"
    area_id: str | None = None
    completeness: str | None = None
