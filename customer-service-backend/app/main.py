"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.router import router
from app.container import build_container
from app.infrastructure.config import Settings, get_settings
from app.services.conversation import ConversationAccessError, ConversationNotFoundError


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    container = build_container(resolved_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        await container.database.create_schema()
        application.state.container = container
        try:
            yield
        finally:
            await container.edu_data.close()
            await container.database.dispose()

    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.container = container
    application.include_router(router)

    @application.exception_handler(ConversationNotFoundError)
    async def not_found_handler(_: Request, exc: ConversationNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"code": "CONVERSATION_NOT_FOUND", "message": str(exc), "data": None},
        )

    @application.exception_handler(ConversationAccessError)
    async def access_handler(_: Request, exc: ConversationAccessError) -> JSONResponse:
        return JSONResponse(
            status_code=403,
            content={"code": "CONVERSATION_FORBIDDEN", "message": str(exc), "data": None},
        )

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.app_host, port=settings.app_port, reload=False)

