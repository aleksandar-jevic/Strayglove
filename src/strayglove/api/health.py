from fastapi import APIRouter

from strayglove.api.deps import DeskDep

router = APIRouter(tags=["health"])


@router.get("/health")
def health(desk: DeskDep) -> dict[str, str]:
    return {"status": "ok", "service": "strayglove", "assistant": desk.assistant.name}
