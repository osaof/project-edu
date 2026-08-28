"""LLM-backed planner using an OpenAI-compatible endpoint."""

from __future__ import annotations

import logging

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TurnPlan
from app.engine.planning.base import TurnPlanner
from app.engine.planning.rule import RuleBasedPlanner
from app.engine.task.definitions import FlowRegistry

logger = logging.getLogger(__name__)


class OpenAIPlanner:
    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        flows: FlowRegistry,
        base_url: str | None = None,
        fallback: TurnPlanner | None = None,
    ) -> None:
        from langchain_openai import ChatOpenAI

        client = ChatOpenAI(model=model, api_key=api_key, base_url=base_url, temperature=0)
        self._planner = client.with_structured_output(TurnPlan)
        self._flows = flows
        self._fallback = fallback

    async def plan(self, state: ConversationState, message: IncomingMessage) -> TurnPlan:
        history = [
            {"role": item.role, "content": item.content or f"[对象:{item.object}]"}
            for item in state.messages[:-1][-8:]
        ]
        active_context = "无"
        if state.active_task is not None:
            flow = self._flows.get(state.active_task.flow_id)
            step = flow.step(state.active_task.step_id)
            active_context = {
                "flowId": flow.id,
                "flowName": flow.name,
                "stepId": step.id,
                "expectedSlot": step.slot_name,
                "collectedSlots": state.active_task.slots,
            }
        prompt = (
            "你是教育客服的本轮意图与槽位规划器。只能选择 task、knowledge、chitchat、clarify 之一。"
            "task 的 flow_id 只能是 order_status_query、learning_progress_query、"
            "refund_application、service_ticket_submission。"
            "存在活跃任务时必须先判断本轮是在回答 expectedSlot，还是明确发起了另一个任务。"
            "只有确实提供了 expectedSlot 的值时，才输出 task/continue、沿用当前 flow_id，并把值放入 extracted_slots；"
            "用户询问“有哪些”“我不知道ID”“怎么选”等是在请求帮助，不是槽位值，应输出 clarify；"
            "用户明确查询订单、学习进度、退款或工单时，应切换到对应的新 flow_id；"
            "普通问候或非业务闲聊输出 chitchat，且不得把文本写入槽位。"
            "order_no 必须是看起来真实的订单号而非随意数字；refund_type 规范化为 personal_reason、"
            "course_unsatisfied、schedule_conflict、duplicate_purchase；ticket_type 规范化为 after_sales、complaint、refund。"
            "信息不足或冲突时选择 clarify。不要回答用户问题，只输出结构化计划。\n"
            f"当前任务上下文：{active_context}\n"
            f"最近消息：{history}\n"
            f"本轮输入：{message.model_dump(mode='json')}"
        )
        try:
            result = await self._planner.ainvoke(prompt)
            plan = TurnPlan.model_validate(result)
            return self._guard_active_slot(state, message, plan)
        except Exception as exc:  # pragma: no cover - network/provider fallback
            if self._fallback is None:
                raise
            logger.warning("LLM planning failed, using fallback: %s", exc)
            return await self._fallback.plan(state, message)

    @staticmethod
    def _guard_active_slot(
        state: ConversationState, message: IncomingMessage, plan: TurnPlan
    ) -> TurnPlan:
        frame = state.active_task
        if (
            frame is None
            or plan.track != "task"
            or plan.intent != "continue"
            or plan.flow_id != frame.flow_id
        ):
            return plan
        slot_name = RuleBasedPlanner.expected_slot(frame.step_id)
        if slot_name is None:
            return plan
        candidate = plan.extracted_slots.get(slot_name, message.text or "")
        if RuleBasedPlanner().looks_like_slot_value(slot_name, str(candidate)):
            return plan
        text = (message.text or "").strip().lower()
        if RuleBasedPlanner.is_smalltalk(text) or RuleBasedPlanner.is_clearly_unrelated(text):
            return TurnPlan(
                track="chitchat",
                intent="business_guardrail",
                confidence=1,
                reason="安全校验阻止非槽位文本进入当前任务",
            )
        return TurnPlan(
            track="clarify",
            intent="slot_or_switch_unclear",
            confidence=1,
            reason=f"安全校验确认输入不是当前槽位 {slot_name} 的有效值",
        )
