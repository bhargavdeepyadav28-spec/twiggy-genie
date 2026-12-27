"""System HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends
from .. import commerce
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.get("/api/share-base")
def share_base():
    from urllib.parse import urlparse
    from ..config import APP_BASE_URL
    u = urlparse(APP_BASE_URL)
    local = u.hostname in (None, "localhost", "127.0.0.1", "0.0.0.0", "::1")
    return {"url": None if local or u.scheme not in ("http", "https") else APP_BASE_URL}


@router.get("/api/security/audit")
def api_security_audit(user: dict[str, Any] = Depends(get_current_user)):
    return {
        "ok": True,
        "events": commerce.get_security_audit_summary(user_id=user["id"], limit=30),
    }
