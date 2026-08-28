"""SQLAlchemy implementation of the conversation repository."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.domain.conversation import ConversationState
from app.infrastructure.database import ConversationRecord


class SqlAlchemyConversationRepository:
    def __init__(self, session_factory: async_sessionmaker) -> None:
        self._session_factory = session_factory

    async def get(self, conversation_id: str) -> ConversationState | None:
        async with self._session_factory() as session:
            record = await session.get(ConversationRecord, conversation_id)
            if record is None:
                return None
            return ConversationState.model_validate(record.state)

    async def save(self, state: ConversationState) -> None:
        payload = state.model_dump(mode="json")
        async with self._session_factory() as session, session.begin():
            record = await session.get(ConversationRecord, state.conversation_id)
            if record is None:
                session.add(
                    ConversationRecord(
                        id=state.conversation_id,
                        user_id=state.user_id,
                        state=payload,
                        created_at=state.created_at,
                        updated_at=state.updated_at,
                    )
                )
            else:
                record.user_id = state.user_id
                record.state = payload
                record.updated_at = state.updated_at

