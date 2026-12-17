from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.agent import run_agent
from ..ai.tools import ToolError, tools_for
from ..config import settings
from ..db import get_db
from ..models import AiLog, PendingAction, Role, User
from ..security import get_current_user, require_role

router = APIRouter(prefix="/ai", tags=["ai"])
CONFIRM_WINDOW = timedelta(minutes=15)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


@router.post("/chat")
def chat(body: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    key = settings.anthropic_api_key if settings.ai_provider.lower() == "claude" else settings.gemini_api_key
    if not key:
        raise HTTPException(503, "AI abhi chalu nahi hai (server par API key set nahi hai)")
    if body.messages[-1].role != "user":
        raise HTTPException(400, "Aakhri message user ka hona chahiye")
    if user.role != Role.developer:
        recent = db.scalars(select(AiLog).where(AiLog.user_id == user.id).order_by(AiLog.id.desc())
                            .limit(settings.ai_daily_limit)).all()
        since = datetime.now(timezone.utc) - timedelta(days=1)
        if sum(1 for r in recent if _aware(r.created_at) >= since) >= settings.ai_daily_limit:
            raise HTTPException(429, "Aaj ke AI messages ki limit poori ho gayi. Kal dobara try karo.")
    msgs = [m.model_dump() for m in body.messages[-20:]]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return run_agent(db, user, msgs)


def _mine(db: Session, user: User, action_id: str) -> PendingAction:
    pa = db.get(PendingAction, action_id)
    if not pa or pa.user_id != user.id:
        raise HTTPException(404, "Ye action nahi mila")
    if pa.status != "pending":
        raise HTTPException(400, f"Ye action pehle hi {pa.status} ho chuka hai")
    return pa


@router.post("/confirm/{action_id}")
def confirm(action_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pa = _mine(db, user, action_id)
    if datetime.now(timezone.utc) - _aware(pa.created_at) > CONFIRM_WINDOW:
        pa.status = "expired"
        db.commit()
        raise HTTPException(400, "Ye action expire ho gaya. AI se dobara bolo.")
    tool = next((t for t in tools_for(user.role) if t.name == pa.tool), None)
    if tool is None or not tool.write:
        raise HTTPException(403, "Is role ko ye action allowed nahi hai")
    try:
        result = tool.run(db, user, pa.args)
    except ToolError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    pa.status = "done"
    db.commit()
    return {"ok": True, "message": pa.summary, "result": result}


@router.post("/cancel/{action_id}")
def cancel(action_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pa = _mine(db, user, action_id)
    pa.status = "cancelled"
    db.commit()
    return {"ok": True}


@router.get("/logs")
def logs(limit: int = 100, db: Session = Depends(get_db), _: User = Depends(require_role(Role.developer))):
    rows = db.scalars(select(AiLog).order_by(AiLog.id.desc()).limit(min(limit, 500)))
    return [{"id": r.id, "user_id": r.user_id, "role": r.role, "tools": r.tools_used, "input_tokens": r.input_tokens,
             "output_tokens": r.output_tokens, "latency_ms": r.latency_ms, "steps": r.steps, "model": r.model,
             "error": r.error, "at": r.created_at}
            for r in rows]