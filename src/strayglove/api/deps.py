"""Shared route dependencies."""

from typing import Annotated

from fastapi import Depends, Request

from strayglove.desk.service import Desk


def get_desk(request: Request) -> Desk:
    return request.app.state.desk


DeskDep = Annotated[Desk, Depends(get_desk)]
