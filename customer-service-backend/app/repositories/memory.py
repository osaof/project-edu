"""In-memory repository for fast unit tests."""

from __future__ import annotations

from app.domain.conversation import ConversationState


class MemoryConversationRepository:
    def __init__(self) -> None:
        self._states: dict[str, ConversationState] = {}

    async def get(self, conversation_id: str) -> ConversationState | None:
        state = self._states.get(conversation_id)
        return None if state is None else state.model_copy(deep=True)

    async def save(self, state: ConversationState) -> None:
        self._states[state.conversation_id] = state.model_copy(deep=True)

