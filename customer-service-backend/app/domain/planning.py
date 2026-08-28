"""Structured output produced by a turn planner."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class TurnPlan(BaseModel):
    track: Literal["task", "knowledge", "chitchat", "clarify"]
    intent: str
    flow_id: str | None = None
    confidence: float = Field(ge=0, le=1)
    reason: str = ""
    extracted_slots: dict[str, Any] = Field(default_factory=dict)


class TraceStep(BaseModel):
    name: str
    status: Literal["ok", "error"] = "ok"
    duration_ms: float = 0
    detail: dict[str, Any] = Field(default_factory=dict)


class TurnResult(BaseModel):
    reply: str
    plan: TurnPlan | None = None
    trace: list[TraceStep] = Field(default_factory=list)

