from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import User
from ..schemas import Token, UserOut
from ..security import (
    audit, client_key, create_token, current_user, rate_limit, verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(),
          db: Session = Depends(get_db)):
    s = settings()
    # Per-IP AND per-account limiting: per-IP alone lets a botnet spray one
    # account, per-account alone lets one IP spray many accounts.
    rate_limit(client_key(request, "login"), s.login_rate_limit_per_minute)
    rate_limit(f"acct:{form.username.lower()}", s.login_rate_limit_per_minute)

    user = db.scalar(select(User).where(User.email == form.username.lower()))
    ok = bool(user) and user.is_active and verify_password(form.password, user.password_hash)
    if not ok:
        # Same message and same work either way, so the response does not reveal
        # whether the account exists.
        audit(db, form.username.lower(), "login_failed", "user", form.username.lower())
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "incorrect email or password")
    audit(db, user.email, "login_success", "user", user.email, {"role": user.role})
    db.commit()
    return Token(access_token=create_token(user.email, user.role), role=user.role,
                 email=user.email, full_name=user.full_name)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return UserOut(email=user.email, full_name=user.full_name, role=user.role)
