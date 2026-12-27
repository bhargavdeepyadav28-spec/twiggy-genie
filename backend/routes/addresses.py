"""Addresses HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends, Query
from .. import commerce
from ..schemas import (
    ReverseGeocodeRequest,
    SavedAddressCreateRequest,
    SavedAddressDefaultRequest,
    SavedAddressUpdateRequest,
)
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.get("/api/addresses")
def api_list_addresses(user: dict[str, Any] = Depends(get_current_user)):
    return {"ok": True, "addresses": commerce.list_saved_addresses(user["id"])}


@router.post("/api/addresses", status_code=201)
def api_add_address(
    req: SavedAddressCreateRequest, user: dict[str, Any] = Depends(get_current_user)
):
    addr = commerce.add_saved_address(
        user_id=user["id"],
        label=req.label,
        address=req.address,
        city=req.city,
        full_name=req.full_name,
        mobile=req.mobile,
        house_no=req.house_no,
        building=req.building,
        street_locality=req.street_locality,
        landmark=req.landmark,
        state=req.state,
        pincode=req.pincode,
        instructions=req.instructions,
        lat=req.lat,
        lng=req.lng,
        is_default=req.is_default,
    )
    return {"ok": True, "address": addr, "user": commerce.get_user_profile(user["id"])}


@router.put("/api/addresses/{address_id}")
def api_update_address(
    address_id: str,
    req: SavedAddressUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    addr = commerce.update_saved_address(
        user_id=user["id"],
        address_id=address_id,
        **req.model_dump(exclude_unset=True),
    )
    return {"ok": True, "address": addr, "user": commerce.get_user_profile(user["id"])}


@router.post("/api/addresses/{address_id}/default")
def api_set_default_address(
    address_id: str,
    req: SavedAddressDefaultRequest | None = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    return commerce.set_default_saved_address(
        user_id=user["id"],
        address_id=address_id,
        clear_incompatible_cart=bool(req.clear_incompatible_cart) if req else False,
    )


@router.delete("/api/addresses/{address_id}")
def api_delete_address(
    address_id: str, user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.delete_saved_address(user_id=user["id"], address_id=address_id)


@router.get("/api/location/search")
def api_location_search(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=12, ge=1, le=30),
):
    return commerce.search_locations(query=q, limit=limit)


@router.post("/api/location/reverse-geocode")
def api_location_reverse_geocode(req: ReverseGeocodeRequest):
    return commerce.reverse_geocode_location(lat=req.lat, lng=req.lng)
