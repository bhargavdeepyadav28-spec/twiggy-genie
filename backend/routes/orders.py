"""Orders HTTP endpoints."""
from __future__ import annotations
import asyncio
import json
from typing import Any
from fastapi import Depends, Header, Request
from fastapi.responses import StreamingResponse
from .. import commerce
from ..commerce import CommerceError
from ..schemas import (
    CancelOrderRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.post("/api/orders/preview")
def api_preview_order(
    req: PreviewOrderRequest, user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.preview_order(user["id"], max_budget=req.max_budget)


@router.post("/api/orders", status_code=201)
def api_place_order(
    req: PlaceOrderRequest, user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.place_order(
        user_id=user["id"],
        confirmation_id=req.confirmation_id,
        delivery_instructions=req.delivery_instructions,
        confirm_high_value=req.confirm_high_value,
        max_budget=req.max_budget,
    )


@router.get("/api/orders")
def api_list_orders(user: dict[str, Any] = Depends(get_current_user)):
    return {"ok": True, "orders": commerce.list_orders(user["id"])}


@router.get("/api/orders/{order_id}")
def api_track_order(order_id: str, user: dict[str, Any] = Depends(get_current_user)):
    return commerce.track_order(user["id"], order_id)


@router.post("/api/orders/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    req: CancelOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    return commerce.cancel_order(user["id"], order_id, req.reason)


@router.get("/api/orders/{order_id}/stream")
async def api_order_stream(
    order_id: str,
    request: Request,
    authorization: str | None = Header(default=None),

):
    """Live order progress via Server-Sent Events (requires Bearer header)."""
    user = get_current_user(authorization)
    # Validate ownership immediately
    initial = commerce.track_order(user["id"], order_id)

    async def event_gen():
        last_status = None
        while True:
            if await request.is_disconnected():
                break
            try:
                cur = commerce.track_order(user["id"], order_id)
            except CommerceError as exc:
                yield f"event: error\ndata: {json.dumps(exc.to_dict())}\n\n"
                break
            if cur["status"] != last_status:
                last_status = cur["status"]
                yield f"event: status\ndata: {json.dumps(cur)}\n\n"
            else:
                yield ": keepalive\n\n"
            if cur["status"] in ("DELIVERED", "CANCELLED"):
                yield f"event: complete\ndata: {json.dumps(cur)}\n\n"
                break
            await asyncio.sleep(2.0)

    _ = initial
    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
