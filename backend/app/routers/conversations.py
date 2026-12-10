"""The handset -> bank channel.

`POST /api/conversations/envelope` is the ONLY production way a conversation
reaches the bank, and its request model has no transcript field. The server
cannot store what it is never sent.
"""
from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from aegisx.tactics import TACTICS

from ..config import settings
from ..db import get_db
from ..models import Conversation, Customer, User
from ..schemas import ConversationEnvelope, TranscriptIn, iso_utc
from ..scoring import analyse_transcript_server_side
from ..security import (
    audit, client_key, current_user, rate_limit, redact, require_role,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.post("/envelope")
def submit_envelope(env: ConversationEnvelope, request: Request,
                    db: Session = Depends(get_db)):
    rate_limit(client_key(request, "envelope"), settings().rate_limit_per_minute)
    if not db.get(Customer, env.customer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown customer")
    unknown = [t for t in env.tactics if t not in TACTICS]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"unknown tactic label(s): {unknown}")

    cid = f"CONV-{uuid.uuid4().hex[:10].upper()}"
    db.add(Conversation(
        id=cid, customer_id=env.customer_id,
        ended_at=env.ended_at or dt.datetime.now(dt.timezone.utc),
        channel=env.channel, score=env.score, tactics_json=list(env.tactics),
        duration_seconds=env.duration_seconds,
        detector_version=env.detector_version,
        local_excerpt=None,            # structurally impossible to populate here
        is_simulated=False,
    ))
    audit(db, "device", "conversation_envelope", "customer", env.customer_id,
          {"score": env.score, "tactics": list(env.tactics),
           "channel": env.channel, "transcript_stored": False})
    db.commit()
    return {"conversation_id": cid, "stored": "envelope_only",
            "transcript_received": False}


@router.get("")
def list_conversations(db: Session = Depends(get_db),
                       user: User = Depends(require_role("analyst")),
                       customer_id: str | None = None, limit: int = 50):
    q = select(Conversation).order_by(desc(Conversation.ended_at))
    if customer_id:
        q = q.where(Conversation.customer_id == customer_id)
    rows = db.scalars(q.limit(min(limit, 200))).all()
    return [{
        "id": c.id, "customer_id": c.customer_id, "ended_at": iso_utc(c.ended_at),
        "channel": c.channel, "score": c.score, "tactics": c.tactics_json or [],
        "duration_seconds": c.duration_seconds, "is_simulated": c.is_simulated,
        # Shown only for simulated demo conversations, and redacted even then.
        "excerpt": redact(c.local_excerpt) if c.is_simulated else None,
    } for c in rows]


@router.post("/analyse-local")
def analyse_local(body: TranscriptIn, request: Request):
    """Server-side scoring of a typed transcript, for the live-call-shield demo.

    This is NOT the production path and the response says so. It exists so the
    demo works where the in-browser model has not loaded. Nothing is stored.
    """
    rate_limit(client_key(request, "analyse"), settings().rate_limit_per_minute)
    return analyse_transcript_server_side(body.text)
