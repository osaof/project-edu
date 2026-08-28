"""Health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, object]:
    container = request.app.state.container
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "status": "ok",
            "plannerProvider": container.settings.planner_provider,
        },
    }

