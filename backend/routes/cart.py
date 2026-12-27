"""Cart HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends
from .. import commerce
from ..schemas import (
    AddToCartRequest,
    ReplaceCartItemRequest,
    UpdateCartItemRequest,
)
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.get("/api/cart")
def api_view_cart(user: dict[str, Any] = Depends(get_current_user)):
    return commerce.view_cart(user["id"])


@router.post("/api/cart/items")
def api_add_to_cart(req: AddToCartRequest, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.add_to_cart(user["id"], req.dish_id, req.quantity)


@router.put("/api/cart/items/{dish_id}")
def api_update_cart_item(
    dish_id: str,
    req: UpdateCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    return commerce.update_cart_item(user["id"], dish_id, req.quantity)


@router.delete("/api/cart/items/{dish_id}")
def api_remove_cart_item(dish_id: str, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.remove_from_cart(user["id"], dish_id)


@router.post("/api/cart/replace")
def api_replace_cart_item(
    req: ReplaceCartItemRequest, user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.replace_cart_item(user["id"], req.old_dish_id, req.new_dish_id, req.quantity)


@router.delete("/api/cart")
def api_clear_cart(user: dict[str, Any] = Depends(get_current_user)):
    return commerce.clear_cart(user["id"])
