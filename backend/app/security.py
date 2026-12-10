"""Authentication, roles, rate limiting, redaction, and the audit chain.

The v0 prototype simulated login in the browser, so any user could "freeze" an
account by flipping React state. Here the server owns identity and every
state-changing route checks a role.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
# PyJWT, not python-jose. pip-audit flagged python-jose (PYSEC-2026-4298) and
# the ecdsa package it pulls in (PYSEC-2026-1325); ecdsa's maintainers state it
# is not hardened against side-channel attack and will not be. PyJWT is
# actively maintained and needs neither. We only ever sign HS256, so nothing
# here depends on what python-jose offered beyond it.
import jwt
from jwt import PyJWTError
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditEvent, User

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

ROLE_RANK = {"customer": 0, "analyst": 1, "admin": 2}


def hash_password(p: str) -> str:
    return pwd.hash(p)


def verify_password(p: str, h: str) -> bool:
    try:
        return pwd.verify(p, h)
    except Exception:
        return False


def create_token(sub: str, role: str) -> str:
    s = settings()
    now = dt.datetime.now(dt.timezone.utc)
    claims = {"sub": sub, "role": role, "iat": now,
              "exp": now + dt.timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(claims, s.jwt_secret, algorithm=s.jwt_algorithm)


def current_user(token: str | None = Depends(oauth2),
                 db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    s = settings()
    try:
        claims = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token")
    user = db.scalar(select(User).where(User.email == claims.get("sub")))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user not found or disabled")
    return user


def require_role(minimum: str):
    def dep(user: User = Depends(current_user)) -> User:
        if ROLE_RANK.get(user.role, -1) < ROLE_RANK[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"requires role {minimum} or higher")
        return user
    return dep


# -- rate limiting ----------------------------------------------------------

_buckets: dict[str, deque] = defaultdict(deque)


def rate_limit(key: str, per_minute: int) -> None:
    """Fixed-window-free sliding counter. In-process only: adequate for a single
    container, and NOT adequate behind multiple replicas, which would need Redis.
    Stated rather than pretended otherwise."""
    now = time.monotonic()
    q = _buckets[key]
    while q and now - q[0] > 60.0:
        q.popleft()
    if len(q) >= per_minute:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "rate limit exceeded; try again shortly")
    q.append(now)


def client_key(request: Request, suffix: str = "") -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{ip}:{suffix}"


# -- redaction --------------------------------------------------------------

# Grouped 13-19 digits (spaces/dashes) is unambiguously card-shaped.
_CARD_GROUPED = re.compile(r"(?<![\d-])\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}(?![\d-])")
# A BARE run of 13-19 digits could be an Amex card or a bank account. We cannot
# tell, so we mask it under a label that does not claim to know which.
_LONG_NUMBER = re.compile(r"(?<!\d)\d{13,19}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")
_ACCT = re.compile(r"(?<!\d)\d{9,18}(?!\d)")
# Matches UPI handles and e-mail addresses alike. Both are PII that has no
# business in a stored transcript excerpt, so both are masked.
_UPI = re.compile(r"\b[\w.\-]+@[a-zA-Z][\w.\-]*\b")
_OTP = re.compile(r"(?<!\d)\d{4,8}(?!\d)")


def redact(text: str | None) -> str:
    """Strip anything that could be a secret or an identifier before storage.

    ORDER IS LOAD-BEARING. Longest/most specific patterns run first, because a
    16-digit card number contains a valid 12-digit Aadhaar match and a valid
    6-digit OTP match inside it. Running OTP first would leave card fragments in
    the stored text. Tested in tests/test_redaction.py.

    A bare 13-19 digit run is masked as [ACCOUNT_OR_CARD] rather than guessing:
    an Amex card and a long account number are not distinguishable without a
    checksum, and mislabelling either in an audit log is worse than admitting
    the ambiguity.
    """
    if not text:
        return ""
    t = text
    t = _CARD_GROUPED.sub("[CARD]", t)
    t = _LONG_NUMBER.sub("[ACCOUNT_OR_CARD]", t)
    t = _AADHAAR.sub("[AADHAAR]", t)  # exactly 12
    t = _ACCT.sub("[ACCOUNT]", t)     # 9-18
    t = _UPI.sub("[UPI_ID]", t)
    t = _OTP.sub("[OTP]", t)          # 4-8, last so it cannot eat the above
    return t


# -- tamper-evident audit log ----------------------------------------------

def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def audit(db: Session, actor: str, action: str, target_type: str = "",
          target_id: str = "", payload: dict | None = None) -> AuditEvent:
    """Append a hash-chained entry.

    entry_hash = SHA256(prev_hash || canonical(actor, action, target, payload))

    Editing or deleting any earlier row invalidates every later entry_hash, so
    tampering is DETECTABLE by /api/audit/verify. It is not prevented -- an
    attacker with write access could recompute the whole chain. Preventing that
    needs an append-only store or an external anchor, which this prototype does
    not have, and the limitation is stated in the README.
    """
    prev = db.scalar(select(AuditEvent.entry_hash).order_by(AuditEvent.id.desc()).limit(1)) or ""
    body = _canonical({"actor": actor, "action": action, "target_type": target_type,
                       "target_id": target_id, "payload": payload or {}})
    h = hashlib.sha256((prev + body).encode("utf-8")).hexdigest()
    ev = AuditEvent(actor=actor, action=action, target_type=target_type,
                    target_id=target_id, payload_json=payload or {},
                    prev_hash=prev, entry_hash=h)
    db.add(ev)
    db.flush()
    return ev


def verify_audit_chain(db: Session) -> dict:
    rows = list(db.scalars(select(AuditEvent).order_by(AuditEvent.id.asc())))
    prev = ""
    for r in rows:
        body = _canonical({"actor": r.actor, "action": r.action,
                           "target_type": r.target_type, "target_id": r.target_id,
                           "payload": r.payload_json or {}})
        expect = hashlib.sha256((prev + body).encode("utf-8")).hexdigest()
        if r.prev_hash != prev or r.entry_hash != expect:
            return {"valid": False, "broken_at_id": r.id, "entries": len(rows)}
        prev = r.entry_hash
    return {"valid": True, "entries": len(rows), "head": prev}
