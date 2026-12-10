"""Demo data. Idempotent, and clearly separated from anything used for metrics."""
from __future__ import annotations

import datetime as dt
import math
import os
import random

from aegisx.simulator import ASSUMPTIONS
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Customer, Payment, User
from .security import audit, hash_password

DEMO_USERS = [
    ("analyst@aegisx.demo", "Priya Deshpande", "analyst"),
    ("admin@aegisx.demo", "Rahul Kulkarni", "admin"),
    ("customer@aegisx.demo", "Sunita Joshi", "customer"),
]

# Demo customers. Balances are DERIVED, not written by hand.
#
# They used to be hand-picked lakh-scale figures, which read well on a demo
# screen and were badly wrong: a customer holding 940,000 while typically paying
# 3,300 is 285x, where every simulated customer the model was trained on sits
# near 5x. `log_balance_before` landed far outside the training range, the model
# extrapolated, and EVERY demo payment scored ~0.98 regardless of what the
# conversation said -- which made the benign control look like a scam and the
# whole product look like it fires on everything.
#
# Deriving them from the simulator's own rule is the structural fix: the demo
# cannot drift away from the training distribution without the simulator
# drifting too. This is the same principle as the shared feature pipeline.
_BALANCE_MULTIPLE = math.exp(float(ASSUMPTIONS["balance_log_offset_mu"]["value"]))

DEMO_CUSTOMERS = [
    # id, name, age band, lang, log-amount mu, sigma
    ("CUST000001", "Sunita Joshi", "60+", "hinglish", 8.1, 0.9),
    ("CUST000002", "Arjun Mehta", "31-45", "en", 7.9, 1.1),
    ("CUST000003", "Lakshmi Iyer", "46-60", "en", 8.3, 0.8),
    ("CUST000004", "Imran Shaikh", "18-30", "hinglish", 7.1, 1.2),
    ("CUST000005", "Kamala Rao", "60+", "hi", 8.4, 0.85),
]

PAYEE_LABELS = ["Rent - landlord", "Electricity bill", "Kirana store", "School fees",
                "Mutual fund SIP", "Medical - clinic", "Mobile recharge",
                "Insurance premium", "Sister", "Grocery delivery"]


def demo_password() -> str:
    """From the environment in any non-development deployment, so the public demo
    does not ship a password that is printed in a public README."""
    return os.environ.get("AEGISX_DEMO_PASSWORD", "aegisx-demo-2026")


def seed_if_empty(db: Session) -> dict:
    created = {"users": 0, "customers": 0, "payments": 0}
    pwd = demo_password()

    for email, name, role in DEMO_USERS:
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, full_name=name, role=role,
                        password_hash=hash_password(pwd)))
            created["users"] += 1

    rng = random.Random(7)
    for cid, name, band, lang, mu, sg in DEMO_CUSTOMERS:
        bal = round(math.exp(mu) * _BALANCE_MULTIPLE, 2)
        if db.get(Customer, cid):
            continue
        db.add(Customer(id=cid, display_name=name, age_band=band,
                        preferred_lang=lang, balance=bal, log_amt_mu=mu,
                        log_amt_sigma=sg, account_age_days=rng.randint(400, 4000),
                        kyc_tier=rng.choice([2, 2, 3]),
                        typical_hour=rng.randint(9, 21)))
        created["customers"] += 1
    db.flush()

    # A believable payment history, so velocity and payee-familiarity features
    # have something real to work with on the very first demo payment.
    if (db.scalar(select(func.count()).select_from(Payment)) or 0) == 0:
        now = dt.datetime.now(dt.timezone.utc)
        for cid, _, _, _, mu, sg in DEMO_CUSTOMERS:
            regulars = [f"P{rng.randint(10**7, 10**8)}" for _ in range(6)]
            labels = rng.sample(PAYEE_LABELS, 6)
            for k in range(44):
                days_ago = rng.uniform(0.2, 85.0)
                i = rng.randrange(6)
                amt = round(min(250000.0, max(40.0, rng.lognormvariate(mu, sg))), 2)
                db.add(Payment(
                    id=f"SEED-{cid[-3:]}-{k:03d}", customer_id=cid,
                    created_at=now - dt.timedelta(days=days_ago),
                    amount=amt, payee_id=regulars[i], payee_label=labels[i],
                    risk_score=0.0, risk_band="low", action="approve",
                    status="completed", is_simulated=False,
                ))
                created["payments"] += 1

    if any(created.values()):
        audit(db, "system", "seed_demo_data", payload=created)
    db.commit()
    return created
