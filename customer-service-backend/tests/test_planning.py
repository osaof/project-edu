from app.domain.conversation import ConversationState, IncomingMessage, TaskFrame
from app.domain.planning import TurnPlan
from app.engine.planning.openai import OpenAIPlanner
from app.engine.planning.rule import RuleBasedPlanner


async def test_rule_planner_routes_refund() -> None:
    planner = RuleBasedPlanner()
    plan = await planner.plan(
        ConversationState(user_id="1"),
        IncomingMessage(text="我想申请退款"),
    )
    assert plan.track == "task"
    assert plan.flow_id == "refund_application"


async def test_rule_planner_continues_active_task() -> None:
    planner = RuleBasedPlanner()
    state = ConversationState(
        user_id="1",
        active_task=TaskFrame(flow_id="order_status_query", step_id="collect_order_no"),
    )
    plan = await planner.plan(state, IncomingMessage(text="ORD000001"))
    assert plan.flow_id == "order_status_query"
    assert plan.extracted_slots["order_no"] == "ORD000001"


async def test_rule_planner_does_not_treat_help_request_as_cohort_slot() -> None:
    planner = RuleBasedPlanner()
    state = ConversationState(
        user_id="1",
        active_task=TaskFrame(flow_id="learning_progress_query", step_id="collect_cohort"),
    )
    plan = await planner.plan(state, IncomingMessage(text="我想要班次ID"))
    assert plan.track == "clarify"
    assert plan.extracted_slots == {}


async def test_rule_planner_keeps_smalltalk_out_of_active_slot() -> None:
    planner = RuleBasedPlanner()
    state = ConversationState(
        user_id="1",
        active_task=TaskFrame(flow_id="order_status_query", step_id="collect_order_no"),
    )
    plan = await planner.plan(state, IncomingMessage(text="你好"))
    assert plan.track == "chitchat"
    assert plan.extracted_slots == {}


async def test_rule_planner_switches_to_new_explicit_task() -> None:
    planner = RuleBasedPlanner()
    state = ConversationState(
        user_id="1",
        active_task=TaskFrame(flow_id="learning_progress_query", step_id="collect_cohort"),
    )
    plan = await planner.plan(state, IncomingMessage(text="我想申请退款"))
    assert plan.track == "task"
    assert plan.flow_id == "refund_application"


def test_llm_plan_guard_rejects_unrelated_text_as_slot_value() -> None:
    state = ConversationState(
        user_id="1",
        active_task=TaskFrame(flow_id="learning_progress_query", step_id="collect_cohort"),
    )
    unsafe_plan = TurnPlan(
        track="task",
        intent="continue",
        flow_id="learning_progress_query",
        confidence=0.9,
        extracted_slots={"cohort_ref": "今天天气怎么样"},
    )
    guarded = OpenAIPlanner._guard_active_slot(
        state, IncomingMessage(text="今天天气怎么样"), unsafe_plan
    )
    assert guarded.track == "chitchat"
    assert guarded.extracted_slots == {}
