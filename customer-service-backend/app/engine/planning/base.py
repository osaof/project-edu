"""Planner port."""

from __future__ import annotations

from typing import Protocol

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TurnPlan


class TurnPlanner(Protocol):
    async def plan(self, state: ConversationState, message: IncomingMessage) -> TurnPlan: ...

