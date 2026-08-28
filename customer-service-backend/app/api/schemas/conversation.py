"""Conversation API contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.conversation import BusinessObject, ConversationMessage, ConversationState
from app.domain.planning import TraceStep, TurnPlan


class SendMessageRequest(BaseModel):
    messageType: Literal["text", "object"] = "text"
    text: str | None = None
    object: BusinessObject | None = None


class ConversationCreated(BaseModel):
    conversationId: str
    userId: str


class MessageProcessed(BaseModel):
    conversationId: str
    message: ConversationMessage
    plan: TurnPlan | None
    trace: list[TraceStep]
    stateVersion: int


class MessageHistory(BaseModel):
    conversationId: str
    list: list[ConversationMessage]
    total: int


class StateView(BaseModel):
    conversationId: str
    activeTask: dict[str, Any] | None
    pausedTasks: list[dict[str, Any]]
    focusedObjects: dict[str, BusinessObject]
    version: int


class Envelope(BaseModel):
    code: int | str = 0
    message: str = "ok"
    data: Any = None


def state_view(state: ConversationState) -> StateView:
    return StateView(
        conversationId=state.conversation_id,
        activeTask=state.active_task.model_dump(mode="json") if state.active_task else None,
        pausedTasks=[task.model_dump(mode="json") for task in state.paused_tasks],
        focusedObjects=state.focused_objects,
        version=state.version,
    )

