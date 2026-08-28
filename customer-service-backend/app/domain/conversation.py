"""Conversation aggregate kept independent from HTTP and persistence details."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


class BusinessObject(BaseModel):
    object_type: Literal["order", "cohort", "series", "ticket", "unknown"]
    object_id: str
    label: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class IncomingMessage(BaseModel):
    message_type: Literal["text", "object"] = "text"
    text: str | None = None
    object: BusinessObject | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "IncomingMessage":
        if self.message_type == "text" and not (self.text and self.text.strip()):
            raise ValueError("文本消息不能为空")
        if self.message_type == "object" and self.object is None:
            raise ValueError("对象消息必须携带 object")
        return self


class ConversationMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    role: Literal["user", "assistant"]
    message_type: Literal["text", "object"] = "text"
    content: str | None = None
    object: BusinessObject | None = None
    created_at: datetime = Field(default_factory=utc_now)


class TaskFrame(BaseModel):
    flow_id: str
    step_id: str = "start"
    slots: dict[str, Any] = Field(default_factory=dict)


class ConversationState(BaseModel):
    conversation_id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str
    active_task: TaskFrame | None = None
    paused_tasks: list[TaskFrame] = Field(default_factory=list)
    focused_objects: dict[str, BusinessObject] = Field(default_factory=dict)
    messages: list[ConversationMessage] = Field(default_factory=list)
    version: int = 0
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def add_user_message(self, incoming: IncomingMessage) -> None:
        self.messages.append(
            ConversationMessage(
                role="user",
                message_type=incoming.message_type,
                content=incoming.text,
                object=incoming.object,
            )
        )
        if incoming.object is not None:
            self.focused_objects[incoming.object.object_type] = incoming.object

    def add_assistant_message(self, content: str) -> ConversationMessage:
        message = ConversationMessage(role="assistant", content=content)
        self.messages.append(message)
        return message

    def touch(self) -> None:
        self.version += 1
        self.updated_at = utc_now()

