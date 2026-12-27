"""Chat HTTP endpoints."""
from __future__ import annotations
import json
from typing import Any
from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from .. import genie_agent
from ..schemas import (
    GenieChatRequest,
)
from fastapi import APIRouter
from .deps import get_current_user


router = APIRouter()


@router.get("/api/stt/config")
def stt_config():
    from .. import stt
    from importlib.util import find_spec
    return {"mode": stt.MODE if stt.MODE == "whisper" and find_spec("faster_whisper") else "browser"}


@router.post("/api/stt")
async def stt_transcribe(request: Request, language: str = "", user: dict[str, Any] = Depends(get_current_user)):
    from fastapi.concurrency import run_in_threadpool
    from .. import stt
    if stt.MODE != "whisper":
        raise HTTPException(404, "Local transcription is not enabled.")
    if language not in ("", "en", "te", "hi"):
        raise HTTPException(422,"Unsupported speech language.")
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > 10_000_000:
            raise HTTPException(413, "Recording is too long.")
    if not audio:
        raise HTTPException(422,"Record speech before submitting.")
    try:
        return {"text": await run_in_threadpool(stt.transcribe, bytes(audio), language)}
    except Exception:
        raise HTTPException(503, "Transcription failed. Check the faster-whisper setup.")


@router.get("/api/genie/sessions")
def api_genie_sessions(user: dict[str, Any] = Depends(get_current_user)):
    return {"ok": True, "sessions": genie_agent.list_chat_sessions(user["id"])}


@router.get("/api/genie/sessions/{session_id}")
def api_genie_messages(session_id: str, user: dict[str, Any] = Depends(get_current_user)):
    genie_agent.require_session(user["id"], session_id)
    return {"ok": True, "messages": genie_agent.get_chat_messages(user["id"], session_id)}


@router.post("/api/genie/chat/stream")
async def api_genie_chat_stream(
    req: GenieChatRequest, user: dict[str, Any] = Depends(get_current_user)
):
    if req.session_id:
        genie_agent.require_session(user["id"], req.session_id)
    async def sse_gen():
        try:
            async for evt in genie_agent.run_genie_turn(
                user_id=user["id"],
                message=req.message,
                session_id=req.session_id, confirmation_id=req.confirmation_id,
                confirm_pending=req.confirm_pending,
                confirm_high_value=req.confirm_high_value,
            ):
                etype = evt.get("type", "message")
                yield f"event: {etype}\ndata: {json.dumps(evt)}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'ok': False, 'message': 'Unable to complete this turn. Please check your cart.'})}\n\n"

    return StreamingResponse(
        sse_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/genie/chat")
async def api_genie_chat(
    req: GenieChatRequest, user: dict[str, Any] = Depends(get_current_user)
):
    final_evt: dict[str, Any] = {}
    async for evt in genie_agent.run_genie_turn(
        user_id=user["id"],
        message=req.message,
        session_id=req.session_id, confirmation_id=req.confirmation_id,
        confirm_pending=req.confirm_pending,
        confirm_high_value=req.confirm_high_value,
    ):
        if evt.get("type") == "done":
            final_evt = evt
    return {"ok": True, **final_evt}
