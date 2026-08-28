"""User-owned business objects prepared for conversational selection."""

from __future__ import annotations

from typing import Literal

from app.api.schemas.business_objects import BusinessObjectOption
from app.domain.conversation import BusinessObject
from app.infrastructure.clients.edu_data import EduDataClient


class BusinessObjectService:
    def __init__(self, edu_data: EduDataClient) -> None:
        self._edu_data = edu_data

    async def list_options(
        self, user_id: str, object_type: Literal["order", "cohort"]
    ) -> list[BusinessObjectOption]:
        if object_type == "order":
            return await self._order_options(user_id)
        return await self._cohort_options(user_id)

    async def _order_options(self, user_id: str) -> list[BusinessObjectOption]:
        payload = await self._edu_data.list_orders(user_id)
        options: list[BusinessObjectOption] = []
        for summary in payload.get("list", [])[:20]:
            detail = await self._edu_data.get_order(user_id, int(summary["orderId"]))
            items = detail.get("items") or [None]
            for item in items:
                item_data = item or {}
                order_no = str(detail.get("orderNo") or summary.get("orderNo"))
                item_name = str(item_data.get("itemName") or "课程订单")
                status = str(
                    item_data.get("orderItemStatusCode")
                    or detail.get("orderStatusCode")
                    or "unknown"
                )
                amount = item_data.get("payableAmount", detail.get("payableAmount"))
                data = {
                    "orderNo": order_no,
                    "orderId": detail.get("orderId"),
                    "orderItemId": item_data.get("orderItemId"),
                    "cohortId": item_data.get("cohortId"),
                    "itemName": item_name,
                    "orderStatusCode": detail.get("orderStatusCode"),
                    "orderItemStatusCode": item_data.get("orderItemStatusCode"),
                    "payableAmount": amount,
                }
                options.append(
                    BusinessObjectOption(
                        title=item_name,
                        description=f"订单号 {order_no}",
                        tags=[self._status_label(status), f"¥{amount}" if amount is not None else "金额待确认"],
                        object=BusinessObject(
                            object_type="order",
                            object_id=order_no,
                            label=f"{item_name} · {order_no}",
                            data=data,
                        ),
                    )
                )
        return options

    async def _cohort_options(self, user_id: str) -> list[BusinessObjectOption]:
        payload = await self._edu_data.list_cohorts(user_id)
        return [
            BusinessObjectOption(
                title=str(item.get("cohortName") or "未命名班次"),
                description=str(item.get("seriesName") or "课程班次"),
                tags=[self._status_label(str(item.get("enrollStatusCode") or "unknown"))],
                object=BusinessObject(
                    object_type="cohort",
                    object_id=str(item.get("cohortId")),
                    label=str(item.get("cohortName") or item.get("cohortId")),
                    data={
                        "cohortId": item.get("cohortId"),
                        "cohortName": item.get("cohortName"),
                        "seriesName": item.get("seriesName"),
                        "enrollStatusCode": item.get("enrollStatusCode"),
                    },
                ),
            )
            for item in payload.get("list", [])[:20]
        ]

    @staticmethod
    def _status_label(status: str) -> str:
        return {
            "pending": "待支付",
            "paid": "已支付",
            "completed": "已完成",
            "cancelled": "已取消",
            "partial_refunded": "部分退款",
            "refunded": "已退款",
            "active": "学习中",
        }.get(status, status)
