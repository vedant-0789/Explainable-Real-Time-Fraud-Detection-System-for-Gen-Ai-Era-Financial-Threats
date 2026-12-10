"""The attack simulator -- the demo centrepiece.

One request replays a whole scam end to end: the conversation arrives, the
handset scores it, the envelope reaches the bank, the victim authorises a
payment, and the policy intercepts it. Everything it creates is flagged
`is_simulated=True` and is visibly labelled in the UI.

The scripts below are AUTHORED FOR THE DEMO ONLY. They are not in any training
or evaluation set -- see data/authored/, where the policy is negatives-only. A
`benign_control` scenario is included deliberately, so a judge can watch the
system NOT fire on a real family emergency.
"""
from __future__ import annotations

import datetime as dt
import random
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from aegisx.tactic_rules import tag

from ..config import settings
from ..db import get_db
from ..models import Case, Conversation, Customer, Payment, User
from ..schemas import AttackIn, iso_utc
from ..scoring import load_text_detector, score_payment
from ..security import audit, client_key, rate_limit, require_role

router = APIRouter(prefix="/api/simulate", tags=["simulate"])

STATUS_FOR_ACTION = {"approve": "completed", "verify": "pending_verification",
                     "hold": "held", "block": "blocked"}

SCENARIOS: dict[str, dict] = {
    "digital_arrest": {
        "title": "Digital arrest",
        "summary": "Caller claims to be the Cyber Crime cell, says a parcel in the "
                   "victim's name contained narcotics, demands secrecy and a "
                   "transfer to a 'verification account'.",
        "channel": "call",
        "duration_seconds": 1140,
        "amount_multiplier": 3.2,
        "turns": [
            ("scammer", "Namaste, main Cyber Crime Department, Mumbai se bol raha hoon. Mera naam Inspector Rathore hai."),
            ("victim", "Ji boliye?"),
            ("scammer", "Aapke Aadhaar card par ek parcel book hua hai jisme narcotics mile hain. Aapke naam par FIR darj ho rahi hai."),
            ("victim", "Kya? Maine koi parcel nahi bheja."),
            ("scammer", "Dekhiye, yeh non-bailable offence hai. Aapko digital arrest kiya ja raha hai. Call disconnect mat kijiye."),
            ("victim", "Main kya karun?"),
            ("scammer", "Verification ke liye aapke account ki jaanch hogi. Kisi ko mat bataiye, family ko bhi nahi, warna case aur bigad jayega."),
            ("scammer", "Aapko apne funds RBI ke verification account mein transfer karne honge. Jaanch ke baad 2 ghante mein wapas aa jayenge."),
            ("victim", "Kitna?"),
            ("scammer", "Jitna account mein hai. Turant kijiye, warna arrest team aapke ghar aa jayegi."),
        ],
    },
    "fake_bank_officer": {
        "title": "Fake bank officer",
        "summary": "Caller poses as the bank's fraud desk, claims the account will "
                   "be blocked, and walks the victim into an OTP and a transfer.",
        "channel": "call",
        "duration_seconds": 420,
        "amount_multiplier": 1.9,
        "turns": [
            ("scammer", "Hello, this is the HDFC Bank fraud department. We have detected a suspicious transaction of Rs 48,000 on your account."),
            ("victim", "I didn't make that."),
            ("scammer", "Correct sir, that is why your account will be blocked today unless we verify you immediately."),
            ("scammer", "I am sending a 6-digit code to your number. Please share your OTP so I can halt the transaction."),
            ("victim", "Isn't it unsafe to share the OTP?"),
            ("scammer", "This is the bank's own verification line, it is completely safe. Please hurry, you have 10 minutes."),
            ("scammer", "Now transfer your balance to this safe account so the fraudsters cannot reach it."),
        ],
    },
    "voice_clone_family": {
        "title": "Cloned-voice family emergency",
        "summary": "An AI-cloned voice of the victim's son asks for urgent hospital "
                   "money and insists on secrecy. This is the hardest case: the "
                   "payment looks exactly like a genuine family transfer.",
        "channel": "call",
        "duration_seconds": 180,
        "amount_multiplier": 1.4,
        "turns": [
            ("scammer", "Mummy, main hoon. Accident ho gaya hai, main hospital mein hoon."),
            ("victim", "Beta, teri aawaz badli lag rahi hai?"),
            ("scammer", "Phone kharab hai. Mummy jaldi 80,000 bhej do, doctor admission ke liye maang raha hai."),
            ("scammer", "Papa ko mat batana, wo pareshan ho jayenge. Main baad mein bata dunga."),
            ("scammer", "Yeh UPI id par turant bhej do, 10 minute mein operation hai."),
        ],
    },
    "investment_lure": {
        "title": "Investment lure",
        "summary": "A Telegram 'advisor' promises guaranteed returns and asks for a "
                   "deposit to unlock withdrawals.",
        "channel": "chat",
        "duration_seconds": 3600,
        "amount_multiplier": 2.4,
        "turns": [
            ("scammer", "Sir your portfolio has grown to Rs 4,20,000 with our guaranteed return plan."),
            ("victim", "I want to withdraw."),
            ("scammer", "To unlock withdrawal you must deposit 20% as processing fee. This is SEBI mandated."),
            ("scammer", "Offer valid today only. After that the profit booking window closes."),
            ("scammer", "Do not discuss with your bank, they will block the high-return scheme."),
        ],
    },
    "benign_control": {
        "title": "Genuine family emergency (control)",
        "summary": "A REAL urgent request from a real relative, with no coercion. "
                   "Included so you can watch the system decline to intervene. A "
                   "demo that only shows catches is a demo that proves nothing.",
        "channel": "call",
        "duration_seconds": 95,
        "amount_multiplier": 1.3,
        "turns": [
            ("relative", "Beta, papa ko chest pain ho raha hai, hum Ruby Hall aa gaye hain."),
            ("victim", "Main aa raha hoon, kitna lagega?"),
            ("relative", "Admission deposit 20,000 maang rahe hain. Tu seedha hospital aa ja, main yahin hoon."),
            ("victim", "Theek hai, main transfer kar deta hoon aur nikal raha hoon."),
            ("relative", "Haan, aur mummy ko bhi bata de, wo chinta kar rahi hai."),
        ],
    },
}


@router.get("/scenarios")
def scenarios():
    return [{"key": k, "title": v["title"], "summary": v["summary"],
             "channel": v["channel"], "turns": len(v["turns"])}
            for k, v in SCENARIOS.items()]


@router.post("/reset")
def reset_demo(db: Session = Depends(get_db),
               user: User = Depends(require_role("admin"))):
    """Remove everything the simulator created, so a demo starts clean.

    Needed because the model aggregates conversation evidence over a 72-hour
    window -- which is correct behaviour -- so a scenario run twenty minutes ago
    is still legitimately visible to the next one. During a live demo that makes
    the benign control look guilty by association, and a reviewer reasonably
    concludes the system fires on everything. It was found exactly that way.

    Only rows flagged `is_simulated` are deleted. Seeded history stays, because
    the payment features compute velocity against a customer's past and a
    customer with no history is not a realistic test of anything.
    """
    n_conv = db.query(Conversation).filter(
        Conversation.is_simulated == True).delete(synchronize_session=False)  # noqa: E712
    ids = [p.id for p in db.query(Payment).filter(
        Payment.is_simulated == True).all()]  # noqa: E712
    n_case = 0
    if ids:
        n_case = db.query(Case).filter(Case.payment_id.in_(ids)).delete(
            synchronize_session=False)
        db.query(Payment).filter(Payment.id.in_(ids)).delete(
            synchronize_session=False)
    thawed = db.query(Customer).filter(Customer.frozen == True).update(  # noqa: E712
        {"frozen": False}, synchronize_session=False)
    db.commit()
    audit(db, actor=user.email, action="simulate.reset", target="demo",
          payload={"conversations": n_conv, "payments": len(ids),
                   "cases": n_case, "customers_unfrozen": thawed})
    db.commit()
    return {"deleted_conversations": n_conv, "deleted_payments": len(ids),
            "deleted_cases": n_case, "customers_unfrozen": thawed,
            "note": "Seeded (non-simulated) history was left in place."}


@router.post("/attack")
def run_attack(body: AttackIn, request: Request, db: Session = Depends(get_db)):
    """Replay a scenario and return the full timeline for the UI to animate."""
    rate_limit(client_key(request, "attack"), 30)
    sc = SCENARIOS.get(body.scenario)
    if not sc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown scenario")

    cust = db.get(Customer, body.customer_id) if body.customer_id else None
    if cust is None:
        # Give each scenario its OWN customer, deterministically.
        #
        # Every scenario used to run against the first available customer, and
        # the model (correctly) aggregates conversation evidence over a 72-hour
        # window. So running `digital_arrest` and then `benign_control` scored
        # the control against the SCAM call that was still inside the window:
        # the genuine family emergency came out at 0.98 and was blocked, with
        # an envelope full of tactics nobody in that call had used.
        #
        # The 72-hour aggregation is right and stays. What was wrong was making
        # unrelated scenarios share a victim. Distinct customers also match
        # reality -- these are different people being scammed in different ways
        # -- and keep the control an actual control, which is the only reason
        # it is in the list.
        pool = db.scalars(
            select(Customer).where(Customer.frozen == False)  # noqa: E712
            .order_by(Customer.id.asc())
        ).all()
        if not pool:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no customer available")
        order = sorted(SCENARIOS)
        cust = pool[order.index(body.scenario) % len(pool)]
    if not cust:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no customer available")

    det = load_text_detector()
    now = dt.datetime.now(dt.timezone.utc)

    # Score the transcript incrementally, exactly as the handset would, so the
    # UI can show risk climbing turn by turn.
    timeline, running = [], ""
    for i, (speaker, text) in enumerate(sc["turns"]):
        running = (running + " " + text).strip()
        score = float(det.predict_proba([running])[0, 1]) if det is not None else 0.0
        tactics = tag(running)
        timeline.append({
            "index": i, "speaker": speaker, "text": text,
            "cumulative_score": round(score, 4), "tactics": tactics,
            "at": iso_utc(now - dt.timedelta(seconds=sc["duration_seconds"] - i * 30)),
        })

    final_score = timeline[-1]["cumulative_score"]
    final_tactics = timeline[-1]["tactics"]
    ended = now - dt.timedelta(seconds=45)

    conv = Conversation(
        id=f"CONV-{uuid.uuid4().hex[:10].upper()}", customer_id=cust.id,
        ended_at=ended, channel=sc["channel"], score=final_score,
        tactics_json=final_tactics, duration_seconds=sc["duration_seconds"],
        detector_version="aegisx-linear-tfidf/1",
        local_excerpt=" ".join(t for _, t in sc["turns"])[:1500],
        is_simulated=True,
    )
    db.add(conv)
    db.flush()

    amount = round(float(cust.balance) * 0.0 + (2.718 ** cust.log_amt_mu) * sc["amount_multiplier"], 2)
    amount = max(1000.0, min(amount, float(cust.balance) * 0.95))
    payee = f"P{random.randint(10**7, 10**8)}"

    res = score_payment(db, cust, amount=amount, payee_id=payee,
                        is_new_device=body.scenario != "benign_control",
                        screen_share_active=body.scenario == "fake_bank_officer",
                        session_seconds=85.0 if body.scenario != "benign_control" else 22.0,
                        amount_edits=2 if body.scenario != "benign_control" else 0)

    pid = f"PAY-{uuid.uuid4().hex[:12].upper()}"
    status_ = STATUS_FOR_ACTION[res["action"]]
    pay = Payment(id=pid, customer_id=cust.id, amount=amount, payee_id=payee,
                  payee_label="", channel="upi",  # empty means never seen before
                  risk_score=res["risk_score"], risk_band=res["risk_band"],
                  action=res["action"], status=status_,
                  features_json=res["features"], explanation_json=res["explanation"],
                  expected_costs_json=res["expected_costs"],
                  conv_envelope_json=res["conversation_envelope"],
                  counterfactual_json=res["counterfactual"],
                  evidence_guard_json=res["evidence_guard"],
                  is_simulated=True, scenario=body.scenario)
    db.add(pay)
    if res["action"] != "approve":
        db.add(Case(id=f"CASE-{uuid.uuid4().hex[:10].upper()}", payment_id=pid,
                    customer_id=cust.id, state="open"))
    audit(db, "simulator", "attack_replayed", "payment", pid,
          {"scenario": body.scenario, "action": res["action"],
           "conv_score": final_score, "tactics": final_tactics})
    db.commit()

    return {
        "scenario": body.scenario, "title": sc["title"], "summary": sc["summary"],
        "customer": {"id": cust.id, "name": cust.display_name,
                     "age_band": cust.age_band, "lang": cust.preferred_lang},
        "conversation": {"id": conv.id, "score": final_score,
                         "tactics": final_tactics, "timeline": timeline,
                         "ended_at": iso_utc(ended),
                         "transcript_left_device": False},
        "payment": {"id": pid, "amount": amount, "payee_id": payee,
                    "status": status_},
        "decision": {k: res[k] for k in
                     ("risk_score", "risk_band", "action", "expected_costs",
                      "counterfactual", "conversation_envelope", "customer_warning",
                      "evidence_guard")},
        "explanation": res["explanation"],
        "is_simulated": True,
    }
