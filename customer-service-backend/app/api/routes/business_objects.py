"""Read-only user business objects for conversational pickers."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import get_user_id
from app.api.schemas.business_objects import BusinessObjectOptions
from app.api.schemas.conversation import Envelope
from app.services.business_objects import BusinessObjectService

router = APIRouter(prefix="/api/v1/business-objects", tags=["business-objects"])
UserId = Annotated[str, Depends(get_user_id)]


def get_business_object_service(request: Request) -> BusinessObjectService:
    return request.app.state.container.business_object_service


@router.get("", response_model=Envelope)
async def list_business_objects(
    object_type: Annotated[
        Literal["order", "cohort"], Query(alias="objectType", description="业务对象类型")
    ],
    user_id: UserId,
    service: Annotated[BusinessObjectService, Depends(get_business_object_service)],
) -> Envelope:
    options = await service.list_options(user_id, object_type)
    return Envelope(
        data=BusinessObjectOptions(
            objectType=object_type,
            list=options,
            total=len(options),
        )
    )
