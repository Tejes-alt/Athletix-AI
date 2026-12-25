import time
from collections import deque
from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from app.api.routes import me
from app.api.analysis import db
from app.core.config import get_settings
from app.genai.model_router import AllProvidersFailed
from app.repositories import assessment_repository as repo
from app.services.explain_service import explain
from app.services import coach_service
from app.schemas.coach import ChatRequest
from app.repositories import conversation_repository as conversations_repo
from app.genai import health
from app.repositories import usage_repository as usage_repo
from app.repositories import analytics_repository as analytics_repo

router = APIRouter(prefix="/api/v1/coach")
calls: deque[float] = deque()  # per process

@router.post("/explain/{assessment_id}")
async def explain_assessment(assessment_id: str, user=Depends(me)):
    found = await db(repo.get(assessment_id, user.id))
    if not found: raise HTTPException(404, "Assessment not found")
    limit()
    try: return await explain(get_settings(), found, user.id)
    except AllProvidersFailed as e:
        why = ", ".join(f"{a['provider']}: {a['error']}" for a in e.attempts)
        raise HTTPException(503, f"{e}. {why}".strip())

def limit():
    now = time.monotonic()
    while calls and now - calls[0] > 60: calls.popleft()
    if len(calls) >= 10: raise HTTPException(429, "Too many AI requests. Try again in a minute.")
    calls.append(now)

@router.post("/chat")
async def chat(req: ChatRequest, user=Depends(me)):
    limit()
    try: return await db(coach_service.chat(get_settings(), user.id, req))
    except coach_service.NotFound as e: raise HTTPException(404, str(e))
    except AllProvidersFailed as e:
        why = ", ".join(f"{a['provider']}: {a['error']}" for a in e.attempts)
        raise HTTPException(503, f"{e}. {why}".strip())

@router.get("/conversations")
async def conversations(limit: int = Query(20, ge=1, le=100), skip: int = Query(0, ge=0), user=Depends(me)):
    return await db(conversations_repo.listing(user.id, limit, skip))

@router.get("/conversations/{key}")
async def conversation(key: str, limit: int = Query(50, ge=1, le=200), skip: int = Query(0, ge=0), user=Depends(me)):
    found = await db(conversations_repo.get(key, user.id, limit, skip))
    if not found: raise HTTPException(404, "Conversation not found")
    return found

@router.delete("/conversations/{key}", status_code=204)
async def remove(key: str, user=Depends(me)):
    if not await db(conversations_repo.delete(key, user.id)): raise HTTPException(404, "Conversation not found")

@router.get("/providers")
async def providers(user=Depends(me)):
    return await health.statuses(get_settings())

usage = APIRouter(prefix="/api/v1/usage")

def timezone_name(tz: str = Query("UTC", max_length=64)):
    """IANA name used to group activity by the viewer's calendar day."""
    try: ZoneInfo(tz)
    except Exception: raise HTTPException(422, "Unknown time zone")
    return tz

def period(start: datetime | None = None, end: datetime | None = None):
    start, end = (d.replace(tzinfo=timezone.utc) if d and not d.tzinfo else d for d in (start, end))
    if start and end and start >= end: raise HTTPException(422, "start must be before end")
    return dict(start=start, end=end)

def filters(provider: Literal["gemini", "groq", "ollama"] | None = None, model: str | None = None,
            status: Literal["ok", "authentication", "rate_limit", "model_not_found", "timeout", "invalid_response", "unavailable"] | None = None,
            dates=Depends(period)):
    return dict(provider=provider, model=model, status=status, **dates)

@usage.get("")
async def history(limit: int = Query(20, ge=1, le=100), skip: int = Query(0, ge=0), f=Depends(filters), user=Depends(me)):
    return await db(usage_repo.listing(user.id, f, limit, skip))

@usage.get("/summary")
async def summary(f=Depends(filters), tz=Depends(timezone_name), user=Depends(me)):
    return await db(usage_repo.summary(user.id, f, tz))

@usage.get("/assessments")
async def assessments(technique: str | None = Query(None, max_length=40), dates=Depends(period),
                      tz=Depends(timezone_name), user=Depends(me)):
    return await db(analytics_repo.summary(user.id, technique=technique, tz=tz, **dates))
