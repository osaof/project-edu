"""Deterministic execution of YAML-defined multi-turn tasks."""

from __future__ import annotations

from typing import Any

from jinja2 import Environment, StrictUndefined

from app.domain.conversation import ConversationState, IncomingMessage, TaskFrame
from app.domain.planning import TurnPlan
from app.engine.task.actions.base import ActionContext, ActionError, ActionRegistry
from app.engine.task.definitions import FlowRegistry
from app.infrastructure.clients.edu_data import EduDataClient, EduDataError


class TaskEngine:
    def __init__(
        self,
        flows: FlowRegistry,
        actions: ActionRegistry,
        edu_data: EduDataClient,
    ) -> None:
        self._flows = flows
        self._actions = actions
        self._edu_data = edu_data
        self._templates = Environment(autoescape=False, undefined=StrictUndefined)

    async def handle(
        self,
        state: ConversationState,
        plan: TurnPlan,
        message: IncomingMessage,
    ) -> str:
        if plan.intent == "cancel":
            return self._cancel(state)

        flow_id = plan.flow_id or (state.active_task.flow_id if state.active_task else None)
        if flow_id is None:
            return "我知道你想办理业务，但还不能确定具体事项。你可以说查订单、查学习进度、申请退款或提交工单。"

        if state.active_task is None:
            state.active_task = TaskFrame(flow_id=flow_id)
        elif state.active_task.flow_id != flow_id:
            state.paused_tasks.append(state.active_task.model_copy(deep=True))
            state.active_task = TaskFrame(flow_id=flow_id)

        frame = state.active_task
        for slot_name, value in plan.extracted_slots.items():
            frame.slots[slot_name] = (
                self._normalize_slot(slot_name, value) if isinstance(value, str) else value
            )
        self._apply_object_slots(frame, message)
        self._apply_current_collect_slot(frame, message, plan)
        return await self._advance(state, frame)

    def _apply_object_slots(self, frame: TaskFrame, message: IncomingMessage) -> None:
        if message.object is None:
            return
        obj = message.object
        frame.slots.update(obj.data)
        if obj.object_type == "order":
            frame.slots["order_no"] = obj.data.get("orderNo") or obj.object_id
            frame.slots["order_id"] = obj.data.get("orderId")
            frame.slots["order_item_id"] = obj.data.get("orderItemId")
            frame.slots["apply_amount"] = obj.data.get("payableAmount")
        elif obj.object_type == "cohort":
            frame.slots["cohort_ref"] = obj.data.get("cohortName") or obj.object_id
            frame.slots["cohort_id"] = obj.data.get("cohortId") or obj.object_id

    def _apply_current_collect_slot(
        self, frame: TaskFrame, message: IncomingMessage, plan: TurnPlan
    ) -> None:
        if plan.intent != "continue" or message.message_type != "text" or not message.text:
            return
        flow = self._flows.get(frame.flow_id)
        step = flow.step(frame.step_id)
        if step.type != "collect" or step.slot_name is None or step.slot_name in frame.slots:
            return
        frame.slots[step.slot_name] = self._normalize_slot(step.slot_name, message.text)

    @staticmethod
    def _normalize_slot(slot_name: str, value: str) -> Any:
        text = value.strip()
        if slot_name == "order_no":
            return text.upper()
        if slot_name == "refund_type":
            mappings = {
                "个人": "personal_reason",
                "不满意": "course_unsatisfied",
                "时间": "schedule_conflict",
                "冲突": "schedule_conflict",
                "重复": "duplicate_purchase",
            }
            if text in {
                "personal_reason",
                "course_unsatisfied",
                "schedule_conflict",
                "duplicate_purchase",
            }:
                return text
            return next((code for word, code in mappings.items() if word in text), "personal_reason")
        if slot_name == "ticket_type":
            if "投诉" in text:
                return "complaint"
            if "退款" in text:
                return "refund"
            return "after_sales"
        return text

    async def _advance(self, state: ConversationState, frame: TaskFrame) -> str:
        flow = self._flows.get(frame.flow_id)
        last_reply: str | None = None
        for _ in range(20):
            step = flow.step(frame.step_id)
            if step.type == "start":
                frame.step_id = self._required_next(step.next_step, step.id)
                continue
            if step.type == "collect":
                if step.slot_name not in frame.slots:
                    return step.response.text if step.response else f"请提供 {step.slot_name}。"
                frame.step_id = self._required_next(step.next_step, step.id)
                continue
            if step.type == "action":
                if step.action == "action_response":
                    template = str(step.args.get("text", "操作已完成。"))
                    last_reply = self._templates.from_string(template).render(slots=frame.slots)
                else:
                    try:
                        result = await self._actions.execute(
                            str(step.action),
                            ActionContext(state=state, slots=frame.slots, edu_data=self._edu_data),
                        )
                    except ActionError as exc:
                        self._recover_from_action_error(frame, str(step.action))
                        return str(exc)
                    except EduDataError as exc:
                        return str(exc)
                    frame.slots.update(result.slot_updates)
                    last_reply = result.reply or last_reply
                frame.step_id = self._required_next(step.next_step, step.id)
                continue
            if step.type == "end":
                completed_name = flow.name
                state.active_task = state.paused_tasks.pop() if state.paused_tasks else None
                if state.active_task is not None:
                    paused_name = self._flows.get(state.active_task.flow_id).name
                    suffix = f"\n\n已恢复之前暂停的“{paused_name}”任务。"
                else:
                    suffix = ""
                return (last_reply or f"{completed_name}已完成。") + suffix
        raise RuntimeError(f"流程 {flow.id} 超过最大推进步数，请检查是否存在循环")

    @staticmethod
    def _recover_from_action_error(frame: TaskFrame, action: str) -> None:
        recovery = {
            "action_lookup_order_status": (
                "collect_order_no",
                {"order_no", "order_id", "order_status", "payment_status", "paid_at"},
            ),
            "action_lookup_learning_progress": (
                "collect_cohort",
                {"cohort_ref", "cohort_id", "cohort_name", "attendance", "video", "homework", "exam"},
            ),
            "action_create_refund": (
                "collect_order_no",
                {"order_no", "order_id", "order_item_id", "apply_amount"},
            ),
            "action_create_service_ticket": (
                "collect_order_no",
                {"order_no", "order_id", "order_item_id"},
            ),
        }.get(action)
        if recovery is None:
            return
        frame.step_id, slot_names = recovery
        for slot_name in slot_names:
            frame.slots.pop(slot_name, None)

    def _cancel(self, state: ConversationState) -> str:
        if state.active_task is None:
            return "当前没有正在进行的任务。"
        cancelled = self._flows.get(state.active_task.flow_id).name
        state.active_task = state.paused_tasks.pop() if state.paused_tasks else None
        if state.active_task is None:
            return f"已取消“{cancelled}”。"
        resumed = self._flows.get(state.active_task.flow_id).name
        return f"已取消“{cancelled}”，并恢复之前的“{resumed}”任务。"

    @staticmethod
    def _required_next(next_step: str | None, step_id: str) -> str:
        if not next_step:
            raise RuntimeError(f"步骤 {step_id} 缺少 next")
        return next_step
