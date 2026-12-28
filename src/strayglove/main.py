"""FastAPI application factory and server entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from strayglove import __version__
from strayglove.api import api_router
from strayglove.config import Settings, get_settings
from strayglove.desk.assistant import build_assistant
from strayglove.desk.service import Desk
from strayglove.errors import AppError, AssistantError, ConflictError, NotFoundError
from strayglove.seed import seed_demo

_STATUS = {NotFoundError: 404, ConflictError: 409, AssistantError: 502}


def create_app(settings: Settings | None = None, desk: Desk | None = None) -> FastAPI:
    """Pass a desk to use it as is (tests); otherwise one is built from the settings."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.desk = desk or Desk(build_assistant(settings), settings.data_dir)
        if desk is None and settings.app_env == "development":
            seed_demo(app.state.desk, date.today())
        yield
        if desk is None:
            app.state.desk.close()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Lost-property desk: a LangGraph workflow with human review.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=_STATUS.get(type(exc), 400), content={"detail": exc.message}
        )

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": __version__,
            "docs": "/docs",
            "health": "/health",
        }

    app.include_router(api_router)
    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "strayglove.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.app_env == "development",
    )
