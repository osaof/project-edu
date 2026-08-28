"""Conversation transaction boundary: load state, run engine, save state."""

from __future__ import annotations

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TurnResult
from app.engine.conversation import ConversationEngine
from app.repositories.base import ConversationRepository


class ConversationNotFoundError(LookupError):
    pass


class ConversationAccessError(PermissionError):
    pass


class ConversationService:
    def __init__(
        self,
        repository: ConversationRepository,
        engine: ConversationEngine,
    ) -> None:
        self._repository = repository
        self._engine = engine

    async def create(self, user_id: str) -> ConversationState:
        state = ConversationState(user_id=user_id)
        await self._repository.save(state)
        return state

    async def get(self, conversation_id: str, user_id: str) -> ConversationState:
        state = await self._repository.get(conversation_id)
        if state is None:
            raise ConversationNotFoundError("会话不存在")
        if state.user_id != user_id:
            raise ConversationAccessError("无权访问该会话")
        return state

    async def handle_message(
        self,
        conversation_id: str,
        user_id: str,
        message: IncomingMessage,
    ) -> tuple[ConversationState, TurnResult]:
        state = await self.get(conversation_id, user_id)
        result = await self._engine.handle(state, message)
        state.touch()
        await self._repository.save(state)
        return state, result

