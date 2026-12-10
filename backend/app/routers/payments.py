"""Payment authorisation, the alert queue, and case actions that really mutate state."""
from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import AnalystFeedback, Case, Customer, Payment, User
from ..schemas import (
    CaseAction, Decision, FeedbackIn, PaymentDetail, PaymentOut, PaymentRequest,
    iso_utc,
)
from ..scoring import score_payment
from ..security import audit, client_key, current_user, rate_limit, require_role

router = APIRouter(prefix="/api", tags=["payments"])

# action -> the payment status the bank actually puts the money in
STATUS_FOR_ACTION = {
    "approve": "completed",
    "verify": "pending_verification",
    "hold": "held",
    "block": "blocked",
}


@router.post("/payments/authorise", response_model=Decision)
def authorise(req: PaymentRequest, request: Request, db: Session = Depends(get_db)):
    """Score a payment and ACT on it. This is the hot path.

    Open to unauthenticated callers because it stands in for the customer's own
    banking app, which authenticates separately; it is rate-limited per IP. In a
    real deployment this would sit behind the bank's own session.
    """
    rate_limit(client_key(request, "authorise"), settings().rate_limit_per_minute)
    cust = db.get(Customer, req.customer_id)
    if not cust:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown customer")
    if cust.frozen:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "account is frozen; payment not attempted")

    res = score_payment(db, cust, amount=req.amount, payee_id=req.payee_id,
                        is_new_device=req.is_new_device,
                        screen_share_active=req.screen_share_active,
                        session_seconds=req.session_seconds,
                        amount_edits=req.amount_edits)

    pid = f"PAY-{uuid.uuid4().hex[:12].upper()}"
    status_ = STATUS_FOR_ACTION[res["action"]]
    pay = Payment(
        id=pid, customer_id=cust.id, amount=req.amount, payee_id=req.payee_id,
        payee_label=req.payee_label, channel=req.channel,
        risk_score=res["risk_score"], risk_band=res["risk_band"],
        action=res["action"], action_source="policy", status=status_,
        features_json=res["features"], explanation_json=res["explanation"],
        expected_costs_json=res["expected_costs"],
        conv_envelope_json=res["conversation_envelope"],
        counterfactual_json=res["counterfactual"],
        evidence_guard_json=res["evidence_guard"],
    )
    db.add(pay)

    # Only non-approvals become cases. An alert queue full of approvals is noise.
    if res["action"] != "approve":
        db.add(Case(id=f"CASE-{uuid.uuid4().hex[:10].upper()}", payment_id=pid,
                    customer_id=cust.id, state="open"))
    if status_ in ("held", "blocked"):
        cust.balance = float(cust.balance)   # funds not debited
    elif status_ == "completed":
        cust.balance = max(0.0, float(cust.balance) - float(req.amount))

    audit(db, "system", "payment_scored", "payment", pid, {
        "amount": req.amount, "risk_score": round(res["risk_score"], 6),
        "action": res["action"], "conv_present": res["conversation_envelope"]["conv_present"],
        "tactics": res["conversation_envelope"]["tactics"],
    })
    db.commit()

    return Decision(payment_id=pid, status=status_, **{
        k: res[k] for k in ("risk_score", "risk_band", "action", "expected_costs",
                            "conversation_envelope", "counterfactual", "customer_warning")
    })


@router.get("/payments", response_model=list[PaymentOut])
def list_payments(db: Session = Depends(get_db),
                  user: User = Depends(require_role("analyst")),
                  limit: int = Query(50, ge=1, le=500),
                  offset: int = Query(0, ge=0),
                  band: str | None = Query(None, pattern="^(low|medium|high|critical)$"),
                  action: str | None = Query(None, pattern="^(approve|verify|hold|block)$"),
                  status_: str | None = Query(None, alias="status", max_length=32),
                  customer_id: str | None = Query(None, max_length=32)):
    q = select(Payment).order_by(desc(Payment.created_at))
    if band:
        q = q.where(Payment.risk_band == band)
    if action:
        q = q.where(Payment.action == action)
    if status_:
        q = q.where(Payment.status == status_)
    if customer_id:
        q = q.where(Payment.customer_id == customer_id)
    rows = db.scalars(q.limit(limit).offset(offset)).all()
    return [PaymentOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/payments/{payment_id}", response_model=PaymentDetail)
def payment_detail(payment_id: str, db: Session = Depends(get_db),
                   user: User = Depends(require_role("analyst"))):
    p = db.get(Payment, payment_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown payment")
    c = db.scalar(select(Case).where(Case.payment_id == payment_id))
    return PaymentDetail(
        **PaymentOut.model_validate(p, from_attributes=True).model_dump(),
        explanation=p.explanation_json or {}, expected_costs=p.expected_costs_json or {},
        conv_envelope=p.conv_envelope_json or {}, features=p.features_json or {},
        counterfactual=p.counterfactual_json or {},
        evidence_guard=p.evidence_guard_json or {},
        case=None if not c else {"id": c.id, "state": c.state,
                                 "disposition": c.disposition, "notes": c.notes,
                                 "assignee": c.assignee},
    )


@router.post("/payments/{payment_id}/case-action")
def case_action(payment_id: str, body: CaseAction, db: Session = Depends(get_db),
                user: User = Depends(require_role("analyst"))):
    """Analyst actions change real backend state and are audit-logged.

    In v0 these were React state flips. Here a hold actually holds the payment,
    a block actually blocks it, and escalation actually freezes the account --
    which is why `block` and `escalate` require an admin.
    """
    p = db.get(Payment, payment_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown payment")
    if body.action in ("block", "escalate") and user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"{body.action} requires an admin")

    c = db.scalar(select(Case).where(Case.payment_id == payment_id))
    if c is None:
        c = Case(id=f"CASE-{uuid.uuid4().hex[:10].upper()}", payment_id=payment_id,
                 customer_id=p.customer_id, state="open")
        db.add(c)
    cust = db.get(Customer, p.customer_id)
    before = {"status": p.status, "case_state": c.state, "frozen": bool(cust.frozen)}

    if body.action == "hold":
        p.status, p.action, p.action_source = "held", "hold", "analyst"
    elif body.action == "release":
        if p.status == "completed":
            raise HTTPException(status.HTTP_409_CONFLICT, "payment already completed")
        p.status, p.action, p.action_source = "completed", "approve", "analyst"
        cust.balance = max(0.0, float(cust.balance) - float(p.amount))
        c.state = "closed"
        c.closed_at = dt.datetime.now(dt.timezone.utc)
    elif body.action == "block":
        p.status, p.action, p.action_source = "blocked", "block", "analyst"
    elif body.action == "escalate":
        c.state = "escalated"
        cust.frozen = True
        p.status = "held" if p.status != "blocked" else "blocked"
    elif body.action == "close":
        c.state = "closed"
        c.closed_at = dt.datetime.now(dt.timezone.utc)

    if body.disposition:
        c.disposition = body.disposition
    if body.note:
        c.notes = (c.notes + "\n" if c.notes else "") + f"[{user.email}] {body.note}"
    c.assignee = user.email

    audit(db, user.email, f"case_{body.action}", "payment", payment_id,
          {"before": before,
           "after": {"status": p.status, "case_state": c.state, "frozen": bool(cust.frozen)},
           "disposition": body.disposition, "role": user.role})
    db.commit()
    return {"payment_id": payment_id, "status": p.status, "case_state": c.state,
            "account_frozen": bool(cust.frozen), "actor": user.email}


@router.post("/payments/{payment_id}/feedback")
def feedback(payment_id: str, body: FeedbackIn, db: Session = Depends(get_db),
             user: User = Depends(require_role("analyst"))):
    """Analyst labels are the only real ground truth a deployed system gets.
    Stored for retraining rather than discarded."""
    if not db.get(Payment, payment_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown payment")
    db.add(AnalystFeedback(payment_id=payment_id, user_email=user.email,
                           label=body.label, was_action_right=body.was_action_right,
                           comment=body.comment))
    audit(db, user.email, "feedback", "payment", payment_id, {"label": body.label})
    db.commit()
    return {"ok": True}


@router.get("/cases")
def list_cases(db: Session = Depends(get_db),
               user: User = Depends(require_role("analyst")),
               state: str | None = Query(None, pattern="^(open|escalated|closed)$"),
               limit: int = Query(50, ge=1, le=500)):
    q = select(Case, Payment).join(Payment, Case.payment_id == Payment.id)
    if state:
        q = q.where(Case.state == state)
    rows = db.execute(q.order_by(desc(Payment.created_at)).limit(limit)).all()
    return [{
        "case_id": c.id, "state": c.state, "disposition": c.disposition,
        "assignee": c.assignee, "payment_id": p.id, "customer_id": p.customer_id,
        "amount": p.amount, "risk_score": p.risk_score, "risk_band": p.risk_band,
        "action": p.action, "status": p.status, "created_at": iso_utc(p.created_at),
        "tactics": (p.conv_envelope_json or {}).get("tactics", []),
        "scenario": p.scenario,
    } for c, p in rows]


@router.get("/payees/{payee_id}/network")
def payee_network(payee_id: str, db: Session = Depends(get_db),
                  user: User = Depends(require_role("analyst"))):
    """Fan-in graph around a payee: which customers paid it, and what else those
    customers paid. This is how mule accounts become visible -- one payee with
    many unrelated senders in a short window."""
    inbound = db.scalars(select(Payment).where(Payment.payee_id == payee_id)).all()
    cust_ids = sorted({p.customer_id for p in inbound})
    siblings = db.scalars(
        select(Payment).where(Payment.customer_id.in_(cust_ids)) if cust_ids
        else select(Payment).where(Payment.id == "")
    ).all()
    nodes = [{"id": payee_id, "type": "payee", "label": payee_id,
              "fan_in": len(cust_ids)}]
    nodes += [{"id": c, "type": "customer", "label": c} for c in cust_ids]
    other = {}
    for p in siblings:
        if p.payee_id == payee_id:
            continue
        other.setdefault(p.payee_id, 0)
        other[p.payee_id] += 1
    nodes += [{"id": k, "type": "payee", "label": k, "fan_in": v}
              for k, v in sorted(other.items(), key=lambda kv: -kv[1])[:25]]
    known = {n["id"] for n in nodes}
    edges = [{"source": p.customer_id, "target": p.payee_id,
              "amount": p.amount, "risk_band": p.risk_band, "status": p.status}
             for p in inbound + siblings
             if p.customer_id in known and p.payee_id in known]
    return {"focus": payee_id, "nodes": nodes, "edges": edges,
            "fan_in_customers": len(cust_ids)}
