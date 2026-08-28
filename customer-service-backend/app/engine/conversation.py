"""Top-level dispatcher for the three mutually exclusive tracks."""

from __future__ import annotations

from time import perf_counter

from app.domain.conversation import ConversationState, IncomingMessage
from app.domain.planning import TraceStep, TurnResult
from app.engine.chitchat.service import ChitchatService
from app.engine.knowledge.service import KnowledgeService
from app.engine.planning.base import TurnPlanner
from app.engine.planning.validator import PlanValidator
from app.engine.task.engine import TaskEngine


class ConversationEngine:
    def __init__(
        self,
        planner: TurnPlanner,
        validator: PlanValidator,
        task_engine: TaskEngine,
        knowledge: KnowledgeService,
        chitchat: ChitchatService,
    ) -> None:
        self._planner = planner
        self._validator = validator
        self._task_engine = task_engine
        self._knowledge = knowledge
        self._chitchat = chitchat

    async def handle(self, state: ConversationState, message: IncomingMessage) -> TurnResult:
        trace: list[TraceStep] = []
        state.add_user_message(message)

        if message.message_type == "object":
            if state.active_task is None:
                reply = "我已收到这个业务对象。请告诉我你想用它查询进度、申请退款，还是提交工单。"
                state.add_assistant_message(reply)
                return TurnResult(reply=reply, trace=[TraceStep(name="object_clarification")])
            from app.domain.planning import TurnPlan

            plan = TurnPlan(
                track="task",
                intent="continue",
                flow_id=state.active_task.flow_id,
                confidence=1,
                reason="对象消息直接进入当前任务轨道",
            )
        else:
            started = perf_counter()
            plan = await self._planner.plan(state, message)
            trace.append(
                TraceStep(
                    name="plan",
                    duration_ms=(perf_counter() - started) * 1000,
                    detail={"track": plan.track, "intent": plan.intent, "flowId": plan.flow_id},
                )
            )

        valid, reason = self._validator.validate(plan)
        if not valid or plan.track == "clarify":
            reply = self._clarification_reply(state)
            trace.append(TraceStep(name="clarify", detail={"reason": reason or plan.reason}))
        elif plan.track == "task":
            started = perf_counter()
            reply = await self._task_engine.handle(state, plan, message)
            trace.append(
                TraceStep(name="task", duration_ms=(perf_counter() - started) * 1000)
            )
        elif plan.track == "knowledge":
            started = perf_counter()
            reply = await self._knowledge.answer(state, plan, message)
            trace.append(
                TraceStep(name="knowledge", duration_ms=(perf_counter() - started) * 1000)
            )
        else:
            reply = await self._chitchat.reply(state, message)
            trace.append(TraceStep(name="chitchat"))

        state.add_assistant_message(reply)
        return TurnResult(reply=reply, plan=plan, trace=trace)

    @staticmethod
    def _clarification_reply(state: ConversationState) -> str:
        if state.active_task is not None:
            return {
                "collect_order_no": "请选择下方“我的订单”中的一项；也可以直接输入完整订单号。",
                "collect_cohort": "请选择下方“我的班次”中的一项，我会继续查询学习进度。",
                "collect_refund_reason": "请简单说明本次退款的具体原因。",
                "collect_refund_type": "请选择：个人原因、课程不满意、时间冲突或重复购买。",
                "collect_ticket_type": "请选择工单类型：售后、投诉或退款。",
                "collect_problem": "请描述你遇到的问题；如果想办理其他业务，也可以直接说。",
            }.get(
                state.active_task.step_id,
                "请补充当前任务需要的信息，或直接说明你想切换办理的业务。",
            )
        return "我还不能确定你的具体需求。你是想咨询课程、查询订单、查看学习进度，还是办理售后？"
