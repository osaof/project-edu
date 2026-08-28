"""Flow definition models and YAML loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field


class StepResponse(BaseModel):
    text: str


class StepDefinition(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    type: Literal["start", "collect", "action", "end"]
    slot_name: str | None = None
    action: str | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    response: StepResponse | None = None
    next_step: str | None = Field(default=None, alias="next")


class FlowDefinition(BaseModel):
    id: str
    name: str
    description: str
    steps: list[StepDefinition]

    def step(self, step_id: str) -> StepDefinition:
        for step in self.steps:
            if step.id == step_id:
                return step
        raise KeyError(f"流程 {self.id} 中不存在步骤 {step_id}")


class FlowRegistry:
    def __init__(self, flows: dict[str, FlowDefinition]) -> None:
        self._flows = flows

    @classmethod
    def load(cls, directory: Path) -> "FlowRegistry":
        flows: dict[str, FlowDefinition] = {}
        for path in sorted(directory.glob("*.yaml")):
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            flow = FlowDefinition.model_validate(raw)
            if flow.id in flows:
                raise ValueError(f"重复流程 ID：{flow.id}")
            flows[flow.id] = flow
        if not flows:
            raise ValueError(f"未在 {directory} 中发现任务流程")
        return cls(flows)

    @property
    def flow_ids(self) -> set[str]:
        return set(self._flows)

    def get(self, flow_id: str) -> FlowDefinition:
        try:
            return self._flows[flow_id]
        except KeyError as exc:
            raise KeyError(f"未知任务流程：{flow_id}") from exc

