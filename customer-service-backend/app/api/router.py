"""Top-level API router."""

from fastapi import APIRouter

from app.api.routes.business_objects import router as business_objects_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.health import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(business_objects_router)
router.include_router(conversations_router)
