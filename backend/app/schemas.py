from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_serializer


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    email: str
    full_name: str


class UserOut(BaseModel):
    email: str
    full_name: str
    role: str


class ConversationEnvelope(BaseModel):
    """What the handset is allowed to send. There is no transcript field.

    Adding one would be a breaking API change, which is the point: the contract
    is the privacy control, not a policy document.
    """
    customer_id: str = Field(max_length=32)
    score: float = Field(ge=0.0, le=1.0)
    tactics: list[str] = Field(default_factory=list, max_length=8)
    channel: Literal["call", "sms", "chat"] = "call"
    duration_seconds: int = Field(default=0, ge=0, le=60 * 60 * 6)
    ended_at: dt.datetime | None = None
    detector_version: str = Field(default="", max_length=40)


class PaymentRequest(BaseModel):
    customer_id: str = Field(max_length=32)
    amount: float = Field(gt=0, le=1e9)
    payee_id: str = Field(max_length=40)
    payee_label: str = Field(default="", max_length=120)
    is_new_device: bool = False
    screen_share_active: bool = False
    session_seconds: float = Field(default=20.0, ge=0, le=36000)
    amount_edits: int = Field(default=0, ge=0, le=100)
    channel: Literal["upi", "imps", "neft", "rtgs"] = "upi"


class Decision(BaseModel):
    payment_id: str
    risk_score: float
    risk_band: str
    action: str
    status: str
    expected_costs: dict[str, float]
    conversation_envelope: dict[str, Any]
    counterfactual: dict[str, Any]
    customer_warning: dict[str, Any] | None = None


class UtcModel(BaseModel):
    """Base for any response carrying a timestamp.

    See iso_utc(): SQLite returns naive datetimes, and a naive ISO string is
    read by the browser as LOCAL time. Doing this on a shared base means a new
    response model cannot forget it.
    """

    @field_serializer("*", when_used="json")
    def _tz(self, v, _info):
        if isinstance(v, dt.datetime) and v.tzinfo is None:
            return v.replace(tzinfo=dt.timezone.utc)
        return v


class PaymentOut(UtcModel):
    id: str
    customer_id: str
    created_at: dt.datetime
    amount: float
    payee_id: str
    payee_label: str
    risk_score: float
    risk_band: str
    action: str
    status: str
    is_simulated: bool
    scenario: str


class PaymentDetail(PaymentOut):
    explanation: dict[str, Any]
    expected_costs: dict[str, Any]
    conv_envelope: dict[str, Any]
    counterfactual: dict[str, Any] = {}
    evidence_guard: dict[str, Any] = {}
    features: dict[str, Any]
    case: dict[str, Any] | None = None


class CaseAction(BaseModel):
    action: Literal["hold", "release", "block", "escalate", "close"]
    disposition: Literal["confirmed_scam", "false_positive", "unclear", ""] = ""
    note: str = Field(default="", max_length=2000)


class FeedbackIn(BaseModel):
    label: Literal["scam", "legitimate", "unclear"]
    was_action_right: bool = True
    comment: str = Field(default="", max_length=2000)


class TranscriptIn(BaseModel):
    text: str = Field(max_length=8000)


class AttackIn(BaseModel):
    scenario: Literal["digital_arrest", "fake_bank_officer", "voice_clone_family",
                      "investment_lure", "benign_control"] = "digital_arrest"
    customer_id: str | None = None


def iso_utc(value: dt.datetime | None) -> str | None:
    """Serialise a timestamp so the browser cannot misread it.

    SQLite does not store timezone information, so datetimes come back from the
    database NAIVE even though every one of them is UTC. Serialised without a
    suffix they become "2026-12-10T14:58:36", and `new Date(...)` in the browser
    reads that as LOCAL time -- which in IST put every payment 5h30m in the
    past, so a live stream of payments made seconds ago displayed "6h ago".

    Values are UTC by construction (`_now` in models.py), so the fix is to say
    so explicitly at the boundary rather than to convert anything.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).isoformat()
