"""Action registry used by YAML task steps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.domain.conversation import ConversationState
from app.infrastructure.clients.edu_data import EduDataClient


class ActionError(RuntimeError):
    """A recoverable business error that can be shown to the user."""


@dataclass(slots=True)
class ActionContext:
    state: ConversationState
    slots: dict[str, Any]
    edu_data: EduDataClient


@dataclass(slots=True)
class ActionResult:
    slot_updates: dict[str, Any] = field(default_factory=dict)
    reply: str | None = None


ActionHandler = Callable[[ActionContext], Awaitable[ActionResult]]


class ActionRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, ActionHandler] = {}

    def register(self, name: str, handler: ActionHandler) -> None:
        if name in self._handlers:
            raise ValueError(f"重复 action：{name}")
        self._handlers[name] = handler

    async def execute(self, name: str, context: ActionContext) -> ActionResult:
        try:
            handler = self._handlers[name]
        except KeyError as exc:
            raise ActionError(f"流程动作尚未注册：{name}") from exc
        return await handler(context)

