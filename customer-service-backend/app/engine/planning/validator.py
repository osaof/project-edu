"""Whitelist validation around non-deterministic planner output."""

from __future__ import annotations

from app.domain.planning import TurnPlan


class PlanValidator:
    def __init__(self, flow_ids: set[str], min_confidence: float) -> None:
        self._flow_ids = flow_ids
        self._min_confidence = min_confidence

    def validate(self, plan: TurnPlan) -> tuple[bool, str | None]:
        if plan.confidence < self._min_confidence:
            return False, "意图置信度不足"
        if plan.track == "task" and plan.intent != "cancel":
            if plan.flow_id not in self._flow_ids:
                return False, "任务流程不在白名单中"
        return True, None

