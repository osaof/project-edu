"""Conversation creation, history, state, and message processing endpoints."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_conversation_service, get_user_id
from app.api.schemas.conversation import (
    ConversationCreated,
    Envelope,
    MessageHistory,
    MessageProcessed,
    SendMessageRequest,
    state_view,
)
from app.domain.conversation import IncomingMessage
from app.services.conversation import ConversationService

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])

Service = Annotated[ConversationService, Depends(get_conversation_service)]
UserId = Annotated[str, Depends(get_user_id)]


@router.post("", response_model=Envelope)
async def create_conversation(service: Service, user_id: UserId) -> Envelope:
    state = await service.create(user_id)
    return Envelope(
        data=ConversationCreated(
            conversationId=state.conversation_id,
            userId=state.user_id,
        )
    )


@router.get("/{conversation_id}/messages", response_model=Envelope)
async def get_messages(
    conversation_id: Annotated[str, Path(description="会话 ID")],
    service: Service,
    user_id: UserId,
) -> Envelope:
    state = await service.get(conversation_id, user_id)
    return Envelope(
        data=MessageHistory(
            conversationId=conversation_id,
            list=state.messages,
            total=len(state.messages),
        )
    )


@router.get("/{conversation_id}/state", response_model=Envelope)
async def get_state(
    conversation_id: Annotated[str, Path(description="会话 ID")],
    service: Service,
    user_id: UserId,
) -> Envelope:
    return Envelope(data=state_view(await service.get(conversation_id, user_id)))


@router.post("/{conversation_id}/messages", response_model=Envelope)
async def send_message(
    conversation_id: Annotated[str, Path(description="会话 ID")],
    body: SendMessageRequest,
    service: Service,
    user_id: UserId,
) -> Envelope:
    state, result = await service.handle_message(
        conversation_id,
        user_id,
        IncomingMessage(
            message_type=body.messageType,
            text=body.text,
            object=body.object,
        ),
    )
    return Envelope(
        data=MessageProcessed(
            conversationId=conversation_id,
            message=state.messages[-1],
            plan=result.plan,
            trace=result.trace,
            stateVersion=state.version,
        )
    )


@router.post("/{conversation_id}/messages/stream")
async def stream_message(
    conversation_id: Annotated[str, Path(description="会话 ID")],
    body: SendMessageRequest,
    service: Service,
    user_id: UserId,
) -> StreamingResponse:
    state, result = await service.handle_message(
        conversation_id,
        user_id,
        IncomingMessage(
            message_type=body.messageType,
            text=body.text,
            object=body.object,
        ),
    )

    async def events():
        for character in result.reply:
            yield f"event: delta\ndata: {json.dumps({'text': character}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)
        final = {
            "conversationId": conversation_id,
            "messageId": state.messages[-1].id,
            "stateVersion": state.version,
            "trace": [step.model_dump(mode="json") for step in result.trace],
        }
        yield f"event: done\ndata: {json.dumps(final, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")

