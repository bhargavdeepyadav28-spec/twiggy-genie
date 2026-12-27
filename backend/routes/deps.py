"""Shared authentication dependencies."""
from __future__ import annotations
from typing import Any
import jwt
from fastapi import Header, HTTPException
from .. import commerce
from ..commerce import CommerceError
from ..security import decode_access_token, extract_bearer_token

def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Missing Authorization: Bearer <token> header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
        return commerce.get_user_profile(str(payload["sub"]))
    except (jwt.PyJWTError, CommerceError) as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_optional_user(authorization: str | None = Header(default=None)) -> dict[str, Any] | None:
    token = extract_bearer_token(authorization)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        return commerce.get_user_profile(str(payload["sub"]))
    except (jwt.PyJWTError, CommerceError):
        return None
