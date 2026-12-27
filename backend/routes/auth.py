"""Auth HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends, Header
from .. import commerce
from ..db import db_session
from ..schemas import (
    ChangePasswordRequest,
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
)
from ..security import decode_access_token, extract_bearer_token
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.post("/api/auth/register", status_code=201)
def register(req: RegisterRequest):
    return commerce.register_user(
        email=req.email,
        password=req.password,
        name=req.name,
        city=req.city,
        address=req.address,
        diet=req.diet,
        allergens=req.allergens,
        default_budget=req.default_budget,
        lat=req.lat,
        lng=req.lng,
    )


@router.post("/api/auth/login")
def login(req: LoginRequest):
    return commerce.login_user(email=req.email, password=req.password)


@router.post("/api/auth/logout")
def logout(authorization: str = Header(), user: dict = Depends(get_current_user)):
    claims = decode_access_token(extract_bearer_token(authorization))
    with db_session() as conn:
        conn.execute("DELETE FROM revoked_sessions WHERE expires <= unixepoch()")
        conn.execute("INSERT OR IGNORE INTO revoked_sessions VALUES (?,?)", (claims["jti"], claims["exp"]))
    return {"ok": True}


@router.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(get_current_user)):
    return {"ok": True, "user": user}


@router.put("/api/auth/profile")
def update_profile(
    req: ProfileUpdateRequest, user: dict[str, Any] = Depends(get_current_user)
):
    updated = commerce.update_user_profile(
        user_id=user["id"],
        name=req.name,
        address=req.address,
        city=req.city,
        lat=req.lat,
        lng=req.lng,
        diet=req.diet,
        allergens=req.allergens,
        default_budget=req.default_budget,
        language=req.language,
        voice_enabled=req.voice_enabled,
        voice_tts=req.voice_tts,
        voice_lang=req.voice_lang,
        clear_incompatible_cart=req.clear_incompatible_cart,
    )
    return {"ok": True, "user": updated, "cart": commerce.view_cart(user["id"])}


@router.post("/api/auth/change-password")
def change_password(
    req: ChangePasswordRequest, authorization: str = Header(), user: dict[str, Any] = Depends(get_current_user)
):
    return commerce.change_user_password(
        user_id=user["id"],
        current_password=req.current_password,
        new_password=req.new_password,
        active_jti=decode_access_token(extract_bearer_token(authorization)).get("jti"),
    )


@router.post("/api/eval/token")
def eval_token(req: EvalTokenRequest):
    return commerce.create_eval_user_and_token(
        diet=req.diet,
        allergens=req.allergens,
        city=req.city,
        budget=req.budget,
        name=req.name,
        address=req.address,
        lat=req.lat,
        lng=req.lng,
    )
