"""The tactic vocabulary AegisX reports to the bank.

These eight labels are the ONLY semantic content that leaves the user's device,
alongside a scalar score and a time delta. No transcript, no token, no n-gram.

The vocabulary is derived from publicly documented modus operandi of Indian
APP-scam families (digital arrest, fake bank officer, fake KYC, courier/parcel,
e-challan, utility disconnection, job/task fraud, investment lure) -- see
docs/RELATED_WORK.md section E.
"""
from __future__ import annotations

TACTICS: tuple[str, ...] = (
    "authority_impersonation",   # claims to be police/CBI/bank/telecom/court
    "threat_of_penalty",         # arrest, account freeze, disconnection, legal action
    "urgency",                   # deadline pressure: "within 2 hours", "turant"
    "secrecy",                   # "tell no one", "do not discuss with family"
    "credential_request",        # OTP, PIN, CVV, password, Aadhaar, card number
    "remote_access",             # AnyDesk/TeamViewer/screen share/install app
    "payment_redirect",          # pay to a "safe"/"verification" account, UPI id, link
    "reward_lure",               # lottery, refund, prize, guaranteed investment return
)

TACTIC_LABELS: dict[str, str] = {
    "authority_impersonation": "Claimed to be an authority",
    "threat_of_penalty": "Threatened arrest or account action",
    "urgency": "Applied time pressure",
    "secrecy": "Demanded secrecy",
    "credential_request": "Asked for OTP or credentials",
    "remote_access": "Asked to install remote-access software",
    "payment_redirect": "Directed payment to another account",
    "reward_lure": "Promised a reward or refund",
}

# Tactics that, on their own, are strong evidence of an APP scam in progress.
# Used by the policy layer, never by the text model (which must learn them).
CRITICAL_TACTICS: frozenset[str] = frozenset(
    {"credential_request", "remote_access", "payment_redirect", "secrecy"}
)

N_TACTICS = len(TACTICS)
TACTIC_INDEX = {t: i for i, t in enumerate(TACTICS)}
