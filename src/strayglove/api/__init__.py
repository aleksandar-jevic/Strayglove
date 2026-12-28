from fastapi import APIRouter

from strayglove.api import health, items, reports

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(items.router, prefix="/api/v1")
api_router.include_router(reports.router, prefix="/api/v1")
