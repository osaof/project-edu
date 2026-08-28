"""Education business actions backed only by edu-data HTTP APIs."""

from __future__ import annotations

from typing import Any

from app.engine.task.actions.base import ActionContext, ActionError, ActionRegistry, ActionResult


def _items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    value = payload.get("list", [])
    return value if isinstance(value, list) else []


async def lookup_order_status(context: ActionContext) -> ActionResult:
    order_no = str(context.slots["order_no"]).upper()
    orders = _items(await context.edu_data.list_orders(context.state.user_id))
    match = next((item for item in orders if str(item.get("orderNo", "")).upper() == order_no), None)
    if match is None:
        raise ActionError(f"没有找到订单 {order_no}，请核对订单号后重试。")
    detail = await context.edu_data.get_order(context.state.user_id, int(match["orderId"]))
    payment = detail.get("paymentSummary") or {}
    return ActionResult(
        slot_updates={
            "order_id": detail["orderId"],
            "order_status": detail.get("orderStatusCode"),
            "payable_amount": detail.get("payableAmount"),
            "payment_status": payment.get("paymentStatusCode"),
            "paid_at": payment.get("paidAt") or "尚未支付",
        }
    )


async def lookup_learning_progress(context: ActionContext) -> ActionResult:
    cohort_ref = str(context.slots["cohort_ref"]).strip()
    cohorts = _items(await context.edu_data.list_cohorts(context.state.user_id))
    match = next(
        (
            item
            for item in cohorts
            if str(item.get("cohortId")) == cohort_ref
            or cohort_ref.lower() in str(item.get("cohortName", "")).lower()
        ),
        None,
    )
    if match is None:
        raise ActionError(f"没有找到班次“{cohort_ref}”，请提供班次 ID 或更完整的名称。")
    progress = await context.edu_data.get_learning_progress(
        context.state.user_id, int(match["cohortId"])
    )
    return ActionResult(
        slot_updates={
            "cohort_id": match["cohortId"],
            "cohort_name": match.get("cohortName", cohort_ref),
            "attendance": progress.get("attendance", {}),
            "video": progress.get("video", {}),
            "homework": progress.get("homework", {}),
            "exam": progress.get("exam", {}),
        }
    )


async def create_refund(context: ActionContext) -> ActionResult:
    order_object = context.state.focused_objects.get("order")
    object_data = order_object.data if order_object is not None else {}
    order_item_id = context.slots.get("order_item_id") or object_data.get("orderItemId")
    amount = context.slots.get("apply_amount") or object_data.get("payableAmount")
    if order_item_id is None or amount is None:
        raise ActionError(
            "当前 edu-data 的订单详情接口未返回订单明细 ID 和可退金额。"
            "请从前端发送包含 orderItemId、payableAmount 的订单对象后继续。"
        )
    result = await context.edu_data.create_refund(
        context.state.user_id,
        int(order_item_id),
        refund_type=str(context.slots["refund_type"]),
        reason=str(context.slots["refund_reason"]),
        amount=float(amount),
    )
    return ActionResult(
        slot_updates={
            "refund_no": result.get("refundNo"),
            "refund_status": result.get("refundStatusCode"),
        }
    )


async def create_service_ticket(context: ActionContext) -> ActionResult:
    order_object = context.state.focused_objects.get("order")
    object_data = order_object.data if order_object is not None else {}
    order_item_id = context.slots.get("order_item_id") or object_data.get("orderItemId")
    if order_item_id is None:
        raise ActionError(
            "当前 edu-data 的订单查询接口未返回 orderItemId。"
            "请从前端发送包含 orderItemId 的订单对象后继续提交工单。"
        )
    profile = await context.edu_data.get_student_profile(context.state.user_id)
    ticket_type = str(context.slots["ticket_type"])
    problem = str(context.slots["problem_description"])
    payload = {
        "ticketType": ticket_type,
        "priorityLevel": "high" if ticket_type == "complaint" else "medium",
        "ticketSource": "customer_service",
        "title": f"智能客服提交的{ticket_type}工单",
        "ticketContent": problem,
        "studentId": profile["studentId"],
        "orderItemId": int(order_item_id),
        "refundRequestId": context.slots.get("refund_request_id"),
    }
    result = await context.edu_data.create_ticket(context.state.user_id, payload)
    return ActionResult(
        slot_updates={
            "ticket_no": result.get("ticketNo"),
            "ticket_status": result.get("ticketStatusCode"),
        }
    )


def build_education_action_registry() -> ActionRegistry:
    registry = ActionRegistry()
    registry.register("action_lookup_order_status", lookup_order_status)
    registry.register("action_lookup_learning_progress", lookup_learning_progress)
    registry.register("action_create_refund", create_refund)
    registry.register("action_create_service_ticket", create_service_ticket)
    return registry

