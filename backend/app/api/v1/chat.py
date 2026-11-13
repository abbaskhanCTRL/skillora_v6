import asyncio
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import client_identity_key, rate_limiter
from app.models.models import ChatSession, ChatTurn, User
from app.schemas.schemas import ChatRequest
from app.services.copilot_service import (
    build_proactive_insights,
    create_action_proposal,
    decide_action_proposal,
    generate_copilot_response,
    list_action_proposals,
)
from app.services.profile_service import ensure_tenant_rls

router = APIRouter(prefix="/chat", tags=["Copilot Chat"])


class ChatFeedbackRequest(BaseModel):
    turn_id: str
    feedback: str  # helpful, not_helpful, inaccurate


class CopilotActionCreateRequest(BaseModel):
    action_type: str
    title: str
    rationale: str
    payload: Dict[str, Any] = {}
    session_id: Optional[str] = None


@router.post("")
@router.post("/")
async def chat_with_copilot(
    req: ChatRequest,
    request: Request,
    session_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Grounded career copilot executing read-only user-owned tools with persistent history."""
    rate_limiter.check(client_identity_key(request, f"chat:{user.id}"), limit=40, window_seconds=60, bucket_name="copilot_chat")
    user_query = (req.message or (req.messages[-1].content if req.messages else "")).strip()
    if not user_query:
        raise HTTPException(status_code=422, detail="Please enter a question for the Career Copilot.")

    result = await generate_copilot_response(
        db,
        user,
        query=user_query,
        analysis_id=req.analysis_id,
        session_id=session_id,
    )

    accept_hdr = request.headers.get("Accept", "").lower()
    if "text/event-stream" in accept_hdr:
        reply_text = result["reply"]
        cit_snippets = [c["snippet"] for c in result["citations"]]

        async def event_generator():
            chunk_size = 24
            for i in range(0, len(reply_text), chunk_size):
                chunk = reply_text[i : i + chunk_size]
                payload = {
                    "content": chunk,
                    "citations": cit_snippets,
                    "tools_invoked": result["tools_invoked"],
                    "session_id": result["session_id"],
                    "turn_id": result["turn_id"],
                    "grounding_mode": result["grounding_mode"],
                    "structured_response": result["structured_response"],
                }
                yield f"data: {json.dumps(payload)}\n\n"
                await asyncio.sleep(0.01)
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return {"data": result, **result}


@router.get("/history")
async def get_chat_history(
    limit: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve persisted tenant-owned Copilot sessions and turns."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(ChatSession)
        .where(ChatSession.tenant_id == user.tenant_id, ChatSession.user_id == user.id)
        .options(selectinload(ChatSession.messages))
        .order_by(ChatSession.updated_at.desc())
        .limit(limit)
    )
    sessions = (await db.execute(stmt)).scalars().all()
    out: List[Dict[str, Any]] = []
    for s in sessions:
        turns = sorted(s.messages or [], key=lambda t: t.created_at)
        out.append(
            {
                "session_id": s.id,
                "analysis_id": s.analysis_id,
                "title": s.title,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "turns": [
                    {
                        "id": t.id,
                        "role": t.role,
                        "content": t.content,
                        "citations": t.citations or [],
                        "tools_invoked": t.tools_invoked or [],
                        "grounding_mode": t.grounding_mode,
                        "feedback": t.feedback,
                        "created_at": t.created_at.isoformat() if t.created_at else None,
                    }
                    for t in turns
                ],
            }
        )
    return {"sessions": out}


@router.post("/feedback")
async def submit_chat_feedback(
    req: ChatFeedbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Record user feedback on an assistant response turn."""
    allowed = {"helpful", "not_helpful", "inaccurate"}
    fb = req.feedback.strip().lower()
    if fb not in allowed:
        raise HTTPException(status_code=422, detail="Feedback must be helpful, not_helpful, or inaccurate.")

    await ensure_tenant_rls(db, user.tenant_id)
    turn = (
        await db.execute(
            select(ChatTurn).where(
                ChatTurn.id == req.turn_id,
                ChatTurn.tenant_id == user.tenant_id,
                ChatTurn.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not turn:
        raise HTTPException(status_code=404, detail="Chat turn not found")

    turn.feedback = fb
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return {"turn_id": turn.id, "feedback": turn.feedback}


@router.get("/proactive")
async def get_proactive_insights(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return event-driven proactive Copilot insights grounded in persisted account events."""
    return await build_proactive_insights(db, user)


@router.get("/actions")
async def get_copilot_action_proposals(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return {"proposals": await list_action_proposals(db, user)}


@router.post("/actions", status_code=201)
async def create_copilot_action_proposal(
    req: CopilotActionCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await create_action_proposal(
            db,
            user,
            action_type=req.action_type,
            title=req.title,
            rationale=req.rationale,
            payload=req.payload,
            session_id=req.session_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/actions/{proposal_id}/approve")
async def approve_copilot_action_proposal(
    proposal_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await decide_action_proposal(db, user, proposal_id, approve=True)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/actions/{proposal_id}/reject")
async def reject_copilot_action_proposal(
    proposal_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await decide_action_proposal(db, user, proposal_id, approve=False)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
