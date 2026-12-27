"""Groups HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends, Query
from .. import commerce
from ..schemas import (
    AddGroupItemRequest,
    CreateGroupOrderRequest,
)
from fastapi import APIRouter
from .deps import get_current_user, get_optional_user


router = APIRouter()


@router.post("/api/groups", status_code=201)
def api_create_group(
    req: CreateGroupOrderRequest, user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.create_group_order(user["id"], req.restaurant_id, req.title)


@router.get("/api/groups/{code}")
def api_get_group(code: str, user: dict[str, Any] | None = Depends(get_optional_user)):
    return commerce.group_view(code, (user or {}).get("id"))


@router.post("/api/groups/{code}/items")
def api_add_group_item(
    code: str,
    req: AddGroupItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    return commerce.add_group_order_item(
        code=code,
        participant_name=req.participant_name,
        dish_id=req.dish_id,
        quantity=req.quantity,
        user_id=user["id"] if user else None,
    )


@router.put("/api/groups/{code}/items/{item_id}")
def api_set_group_item(code: str, item_id: int, quantity: int = Query(ge=0, le=50), user: dict[str, Any] = Depends(get_current_user)):
    return commerce.set_group_item(user["id"], code, item_id, quantity)


@router.post("/api/groups/{code}/join")
def api_join_group(code: str, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.join_group(user["id"], code)


@router.delete("/api/groups/{code}/members/{member_id}")
def api_remove_member(code: str, member_id: str, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.remove_group_member(user["id"], code, member_id)


@router.post("/api/groups/{code}/status")
def api_group_status(code: str, open: bool, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.set_group_open(user["id"], code, open)


@router.post("/api/groups/{code}/import")
def api_import_group(code: str, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.import_group_to_host_cart(user["id"], code)
