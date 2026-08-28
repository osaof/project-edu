"""Natural, bounded chitchat responders."""

from __future__ import annotations

import logging

from app.domain.conversation import ConversationState, IncomingMessage

logger = logging.getLogger(__name__)


class ChitchatService:
    """Deterministic fallback used when no model is configured or available."""

    async def reply(self, state: ConversationState, message: IncomingMessage) -> str:
        text = (message.text or "").strip()
        if text in {"你好", "您好", "嗨", "hi", "hello", "在吗"}:
            return "你好！有什么可以帮你？"
        if any(word in text for word in ("谢谢", "感谢", "辛苦了")):
            return "不客气！还有教育平台相关问题可以继续问我。"
        return "抱歉，我只负责教育平台的课程、订单、学习进度和售后问题。"


class OpenAIChitchatService:
    """LLM-backed small-talk responder with a strict business boundary."""

    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        base_url: str | None = None,
        fallback: ChitchatService | None = None,
    ) -> None:
        from langchain_openai import ChatOpenAI

        self._client = ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            temperature=0.3,
        )
        self._fallback = fallback or ChitchatService()

    async def reply(self, state: ConversationState, message: IncomingMessage) -> str:
        history = [
            {"role": item.role, "content": item.content or "[业务对象]"}
            for item in state.messages[:-1][-6:]
        ]
        prompt = (
            "你是教育平台智能客服的闲聊助手。直接回答用户本轮消息，不要复述能力清单。"
            "问候要自然简短，例如用户说“你好”只需友好问候。"
            "如果话题超出课程、班次、订单、学习进度、退款或售后范围，简短说明你只负责教育平台相关问题。"
            "不要编造课程、订单或用户数据。回复不超过60个汉字。\n"
            f"最近对话：{history}\n用户消息：{message.text or ''}"
        )
        try:
            result = await self._client.ainvoke(prompt)
            content = result.content
            reply = content if isinstance(content, str) else str(content)
            if reply.strip():
                return reply.strip()
        except Exception as exc:  # pragma: no cover - network/provider fallback
            logger.warning("LLM chitchat failed, using fallback: %s", exc)
        return await self._fallback.reply(state, message)
