"""Deterministic planner used for local development and graceful degradation."""

from __future__ import annotations

import re

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TurnPlan


class RuleBasedPlanner:
    _order_pattern = re.compile(r"\bORD[A-Z0-9_-]+\b", re.IGNORECASE)

    async def plan(self, state: ConversationState, message: IncomingMessage) -> TurnPlan:
        text = (message.text or "").strip()
        normalized = text.lower()
        slots: dict[str, str] = {}
        order_match = self._order_pattern.search(text)
        if order_match:
            slots["order_no"] = order_match.group(0).upper()

        if "取消" in text and state.active_task is not None:
            return TurnPlan(track="task", intent="cancel", confidence=1, extracted_slots=slots)

        detected = self._detect_task(normalized)
        if detected is not None:
            return TurnPlan(
                track="task",
                intent=detected,
                flow_id=detected,
                confidence=0.95,
                reason="命中确定性业务关键词",
                extracted_slots=slots,
            )

        if self.is_smalltalk(normalized) or self.is_clearly_unrelated(normalized):
            return TurnPlan(track="chitchat", intent="smalltalk", confidence=0.95)

        if state.active_task is not None:
            expected_slot = self.expected_slot(state.active_task.step_id)
            if expected_slot and self.looks_like_slot_value(expected_slot, text):
                slots[expected_slot] = text
                return TurnPlan(
                    track="task",
                    intent="continue",
                    flow_id=state.active_task.flow_id,
                    confidence=0.9,
                    reason=f"输入符合当前槽位 {expected_slot}",
                    extracted_slots=slots,
                )
            return TurnPlan(
                track="clarify",
                intent="slot_or_switch_unclear",
                confidence=0.9,
                reason="输入不像当前待收集槽位，也未识别到明确的新任务",
            )

        if any(word in text for word in ("课程", "班次", "学什么", "适合", "多少钱")):
            return TurnPlan(
                track="knowledge",
                intent="course_consultation",
                confidence=0.85,
                reason="课程信息咨询",
            )
        if any(word in text for word in ("政策", "规则", "多久", "开课")):
            return TurnPlan(track="knowledge", intent="policy_faq", confidence=0.75)
        return TurnPlan(track="chitchat", intent="business_guardrail", confidence=0.7)

    @staticmethod
    def is_smalltalk(text: str) -> bool:
        return text in {"你好", "您好", "嗨", "hi", "hello", "在吗", "谢谢", "感谢"}

    @staticmethod
    def is_clearly_unrelated(text: str) -> bool:
        return any(word in text for word in ("天气", "新闻", "股票", "电影", "游戏", "笑话", "星座"))

    @staticmethod
    def expected_slot(step_id: str) -> str | None:
        return {
            "collect_order_no": "order_no",
            "collect_cohort": "cohort_ref",
            "collect_refund_reason": "refund_reason",
            "collect_refund_type": "refund_type",
            "collect_ticket_type": "ticket_type",
            "collect_problem": "problem_description",
        }.get(step_id)

    def looks_like_slot_value(self, slot_name: str, text: str) -> bool:
        if not text:
            return False
        normalized = text.strip().lower()
        if self.is_smalltalk(normalized) or self.is_clearly_unrelated(normalized):
            return False
        if slot_name == "order_no":
            return self._order_pattern.fullmatch(text) is not None
        if any(word in text for word in ("不知道", "有哪些", "怎么选", "怎么查", "我想要", "是什么", "哪里看")):
            return False
        if slot_name == "cohort_ref":
            return text.isdigit() or any(marker in text for marker in ("班", "期", "营"))
        if slot_name == "refund_type":
            return normalized in {
                "personal_reason", "course_unsatisfied", "schedule_conflict", "duplicate_purchase"
            } or any(word in text for word in ("个人", "不满意", "时间", "冲突", "重复"))
        if slot_name == "ticket_type":
            return normalized in {"after_sales", "complaint", "refund"} or any(
                word in text for word in ("售后", "投诉", "退款")
            )
        return len(text) >= 2

    @staticmethod
    def _detect_task(text: str) -> str | None:
        if any(word in text for word in ("退款", "退费", "退课")):
            return "refund_application"
        if any(word in text for word in ("投诉", "工单", "人工客服", "售后")):
            return "service_ticket_submission"
        if any(word in text for word in ("学习进度", "学到哪", "出勤", "作业进度", "考试进度")):
            return "learning_progress_query"
        if "订单" in text and any(word in text for word in ("查", "状态", "怎么样", "情况")):
            return "order_status_query"
        return None
