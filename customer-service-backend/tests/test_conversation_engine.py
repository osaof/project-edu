from pathlib import Path

from app.domain.conversation import BusinessObject, ConversationState, IncomingMessage, TaskFrame
from app.domain.planning import TurnPlan
from app.engine.chitchat.service import ChitchatService
from app.engine.conversation import ConversationEngine
from app.engine.knowledge.service import KnowledgeService
from app.engine.planning.rule import RuleBasedPlanner
from app.engine.planning.validator import PlanValidator
from app.engine.task.actions.education import build_education_action_registry
from app.engine.task.definitions import FlowRegistry
from app.engine.task.engine import TaskEngine
from app.repositories.memory import MemoryConversationRepository
from app.services.conversation import ConversationService


class FakeEduDataClient:
    async def list_orders(self, user_id: str):
        return {
            "list": [
                {
                    "orderId": 7,
                    "orderNo": "ORD000001",
                    "orderStatusCode": "paid",
                }
            ]
        }

    async def get_order(self, user_id: str, order_id: int):
        return {
            "orderId": order_id,
            "orderNo": "ORD000001",
            "orderStatusCode": "paid",
            "payableAmount": 1999,
            "paymentSummary": {"paymentStatusCode": "paid", "paidAt": "2026-01-01 10:00:00"},
        }

    async def list_cohorts(self, user_id: str):
        return {"list": [{"cohortId": 11, "cohortName": "Python 第一期"}]}

    async def get_learning_progress(self, user_id: str, cohort_id: int):
        return {
            "attendance": {"presentCount": 3, "totalSessions": 4},
            "video": {"completedVideos": 5, "totalVideos": 6},
            "homework": {"submittedCount": 2, "totalHomeworks": 3},
            "exam": {"submittedCount": 1, "totalExams": 1},
        }


def build_service() -> ConversationService:
    flows = FlowRegistry.load(Path(__file__).parents[1] / "config" / "flows")
    client = FakeEduDataClient()
    task_engine = TaskEngine(flows, build_education_action_registry(), client)  # type: ignore[arg-type]
    engine = ConversationEngine(
        planner=RuleBasedPlanner(),
        validator=PlanValidator(flows.flow_ids, 0.55),
        task_engine=task_engine,
        knowledge=KnowledgeService(client),  # type: ignore[arg-type]
        chitchat=ChitchatService(),
    )
    return ConversationService(MemoryConversationRepository(), engine)


async def test_order_query_completes_a_two_turn_flow() -> None:
    service = build_service()
    state = await service.create("1001")

    state, first = await service.handle_message(
        state.conversation_id,
        "1001",
        IncomingMessage(text="帮我查一下订单状态"),
    )
    assert "订单号" in first.reply
    assert state.active_task is not None

    state, second = await service.handle_message(
        state.conversation_id,
        "1001",
        IncomingMessage(text="ORD000001"),
    )
    assert "paid" in second.reply
    assert "1999" in second.reply
    assert state.active_task is None
    assert state.version == 2


async def test_unknown_text_uses_business_chitchat_guardrail() -> None:
    service = build_service()
    state = await service.create("1001")
    _, result = await service.handle_message(
        state.conversation_id,
        "1001",
        IncomingMessage(text="你好"),
    )
    assert result.reply == "你好！有什么可以帮你？"


async def test_failed_order_lookup_returns_to_collect_step() -> None:
    service = build_service()
    state = await service.create("1001")
    await service.handle_message(
        state.conversation_id, "1001", IncomingMessage(text="帮我查一下订单状态")
    )
    state, result = await service.handle_message(
        state.conversation_id, "1001", IncomingMessage(text="ORD404")
    )
    assert "没有找到订单" in result.reply
    assert state.active_task is not None
    assert state.active_task.step_id == "collect_order_no"
    assert "order_no" not in state.active_task.slots


async def test_selected_object_replaces_stale_slot_value() -> None:
    flows = FlowRegistry.load(Path(__file__).parents[1] / "config" / "flows")
    client = FakeEduDataClient()
    task_engine = TaskEngine(flows, build_education_action_registry(), client)  # type: ignore[arg-type]
    state = ConversationState(
        user_id="1001",
        active_task=TaskFrame(
            flow_id="learning_progress_query",
            step_id="lookup_progress",
            slots={"cohort_ref": "1111"},
        ),
    )
    message = IncomingMessage(
        message_type="object",
        object=BusinessObject(
            object_type="cohort",
            object_id="11",
            label="Python 第一期",
            data={"cohortId": 11, "cohortName": "Python 第一期"},
        ),
    )
    reply = await task_engine.handle(
        state,
        TurnPlan(
            track="task",
            intent="continue",
            flow_id="learning_progress_query",
            confidence=1,
        ),
        message,
    )
    assert "Python 第一期" in reply
    assert state.active_task is None
