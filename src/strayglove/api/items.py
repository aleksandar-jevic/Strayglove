from fastapi import APIRouter, status

from strayglove.api.deps import DeskDep
from strayglove.desk.vocabulary import STATIONS
from strayglove.models import (
    Category,
    FoundItem,
    FoundItemCreate,
    FoundItemCreated,
    ItemStatus,
)

router = APIRouter(tags=["found items"])


@router.get("/stations")
def list_stations() -> list[str]:
    return list(STATIONS)


@router.get("/items")
def list_items(
    desk: DeskDep, status: ItemStatus | None = None, category: Category | None = None
) -> list[FoundItem]:
    return desk.store.list_items(status, category)


@router.post("/items", status_code=status.HTTP_201_CREATED)
def add_item(new: FoundItemCreate, desk: DeskDep) -> FoundItemCreated:
    return desk.add_item(new)


@router.get("/items/{item_id}")
def get_item(item_id: int, desk: DeskDep) -> FoundItem:
    return desk.store.get_item(item_id)
