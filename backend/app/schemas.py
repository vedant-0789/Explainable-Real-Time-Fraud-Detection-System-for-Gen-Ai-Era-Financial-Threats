from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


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


class PaymentOut(BaseModel):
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
