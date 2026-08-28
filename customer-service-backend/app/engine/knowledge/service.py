"""Knowledge retrieval from live business data and local FAQ."""

from __future__ import annotations

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TurnPlan
from app.infrastructure.clients.edu_data import EduDataClient, EduDataError


class KnowledgeService:
    def __init__(self, edu_data: EduDataClient) -> None:
        self._edu_data = edu_data

    async def answer(
        self,
        state: ConversationState,
        plan: TurnPlan,
        message: IncomingMessage,
    ) -> str:
        text = message.text or ""
        if plan.intent == "course_consultation":
            try:
                payload = await self._edu_data.search_series(text, state.user_id)
            except EduDataError as exc:
                return f"课程数据暂时查询失败：{exc}。你可以稍后再试。"
            items = payload.get("list", [])
            if not items:
                return "暂时没有找到匹配的在售课程。你可以告诉我更具体的课程名称或学习方向。"
            summaries = []
            for item in items[:3]:
                name = item.get("seriesName", "未命名课程")
                mode = item.get("deliveryModeCode", "授课方式待确认")
                price = item.get("minSalePrice")
                summaries.append(f"{name}（{mode}，起售价 {price} 元）")
            return "我找到这些课程：" + "；".join(summaries) + "。你想进一步了解哪个班次？"

        if "退款" in text or "退费" in text:
            return "退款需要基于已支付的订单明细申请，具体可退金额和处理结果以订单状态为准。你也可以直接说“我要退款”进入办理流程。"
        if "开课" in text:
            return "开课时间以具体班次信息为准。我可以按课程名称帮你查询当前可报名班次。"
        return "这类制度问题需要从 FAQ 或知识库检索；当前架构已经预留 Knowledge Provider，后续接入向量库即可扩展。"

