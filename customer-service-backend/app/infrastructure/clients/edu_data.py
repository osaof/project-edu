"""Async adapter for the existing edu-data HTTP service."""

from __future__ import annotations

from typing import Any

import httpx


class EduDataError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int = 502) -> None:
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class EduDataClient:
    def __init__(self, base_url: str, timeout_seconds: float = 5.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        user_id: str | None = None,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        headers = {"X-User-Id": user_id} if user_id is not None else None
        try:
            response = await self._client.request(
                method,
                path,
                headers=headers,
                params=params,
                json=json,
            )
        except httpx.TimeoutException as exc:
            raise EduDataError("EDU_DATA_TIMEOUT", "教育数据服务响应超时") from exc
        except httpx.HTTPError as exc:
            raise EduDataError("EDU_DATA_UNAVAILABLE", "教育数据服务暂时不可用") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise EduDataError("EDU_DATA_INVALID_RESPONSE", "教育数据服务返回了无效响应") from exc

        if response.is_error or payload.get("code") != 0:
            raise EduDataError(
                str(payload.get("code", "EDU_DATA_ERROR")),
                str(payload.get("message", "教育数据服务调用失败")),
                response.status_code,
            )
        return payload.get("data")

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    async def search_series(self, keyword: str, user_id: str | None = None) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/series",
            user_id=user_id,
            params={"keyword": keyword, "pageNo": 1, "pageSize": 5},
        )

    async def list_orders(self, user_id: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/orders",
            user_id=user_id,
            params={"pageNo": 1, "pageSize": 100},
        )

    async def get_order(self, user_id: str, order_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/orders/{order_id}", user_id=user_id)

    async def get_student_profile(self, user_id: str) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/me/student-profile", user_id=user_id)

    async def list_cohorts(self, user_id: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/me/cohorts",
            user_id=user_id,
            params={"pageNo": 1, "pageSize": 100},
        )

    async def get_learning_progress(self, user_id: str, cohort_id: int) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/api/v1/me/cohorts/{cohort_id}/progress",
            user_id=user_id,
        )

    async def create_refund(
        self,
        user_id: str,
        order_item_id: int,
        *,
        refund_type: str,
        reason: str,
        amount: float,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/v1/order-items/{order_item_id}/refund-requests",
            user_id=user_id,
            json={
                "refundType": refund_type,
                "refundReason": reason,
                "applyAmount": amount,
                "remark": "由智能客服提交",
            },
        )

    async def create_ticket(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/service-tickets",
            user_id=user_id,
            json=payload,
        )

