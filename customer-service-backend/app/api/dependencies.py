"""FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Header, HTTPException, Request

from app.services.conversation import ConversationService


def get_user_id(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> str:
    if x_user_id is None or not x_user_id.strip():
        raise HTTPException(status_code=401, detail="缺少请求头 X-User-Id")
    if not x_user_id.isdigit():
        raise HTTPException(status_code=401, detail="X-User-Id 必须为数字")
    return x_user_id


def get_conversation_service(request: Request) -> ConversationService:
    return request.app.state.container.conversation_service


UserId = Annotated[str, get_user_id]

