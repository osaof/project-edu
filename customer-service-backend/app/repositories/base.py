"""Persistence port used by the service layer."""

from __future__ import annotations

from typing import Protocol

from app.domain.conversation import ConversationState


class ConversationRepository(Protocol):
    async def get(self, conversation_id: str) -> ConversationState | None: ...

    async def save(self, state: ConversationState) -> None: ...

