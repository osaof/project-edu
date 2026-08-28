"""Business-object picker API contracts."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.conversation import BusinessObject


class BusinessObjectOption(BaseModel):
    title: str
    description: str
    tags: list[str] = Field(default_factory=list)
    selectable: bool = True
    object: BusinessObject


class BusinessObjectOptions(BaseModel):
    objectType: str
    list: list[BusinessObjectOption]
    total: int
