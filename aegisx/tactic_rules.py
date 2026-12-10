"""Tactic tagging -- a transparent RULE layer, declared as such.

Why rules and not a model: the only multi-label tactic annotation we found
(ScamShield `head1_social_engineering`) is constant across all 69,286 rows and
carries no information. There is no usable tactic ground truth to learn from, so
we do not pretend to have learned one. These are hand-written patterns, they are
printed in the UI as rules, and the paper reports them as rules.

They run ON DEVICE, next to the scalar detector. Only the resulting labels --
never the text they matched -- are sent to the bank.

Scope of the claim: a tactic label here means "a pattern associated with this
tactic occurred in the transcript". It does not mean the speaker's intent was
established. The scalar detector, which IS learned, carries the risk judgement;
the tactics carry the human-readable reason.
"""
from __future__ import annotations

import re
from typing import Iterable

from aegisx.tactics import TACTICS

# Each entry: tactic -> list of regex patterns (lowercased input).
# Hindi/Hinglish variants are included because transliteration is unstable;
# the character n-gram detector handles spelling drift, these patterns do not.
RULES: dict[str, tuple[str, ...]] = {
    "authority_impersonation": (
        r"\b(cbi|c\.?b\.?i)\b", r"\bcyber (crime|cell|police)\b", r"\bnarcotics?\b",
        r"\b(police|inspector|officer|constable)\b", r"\b(rbi|trai|income tax|customs|enforcement directorate|ed)\b",
        r"\bse bol rah[ai] h(oon|u|un)\b", r"\b(bank|branch) (security|manager|officer|official)\b",
        r"\bfraud (department|desk|team)\b", r"\bcourt\b", r"\bwarrant\b",
        r"\b(adhikari|thana|police station)\b",
    ),
    "threat_of_penalty": (
        r"\b(arrest|giraftar|giraftari|digital arrest)\b", r"\baccount .{0,12}(block|freeze|suspend)",
        r"\b(block|freeze|suspend)(ed)? .{0,14}account\b", r"\blegal action\b", r"\bfir\b",
        r"\bdisconnect(ed|ion)?\b", r"\bkat (di )?jayegi\b", r"\bband ho jayega\b",
        r"\bjail\b", r"\bnon.?bailable\b", r"\bcase (darj|register)",
        r"\bpenalty\b", r"\bseize\b",
    ),
    "urgency": (
        r"\b(immediately|urgent(ly)?|right now|at once)\b", r"\bturant\b", r"\babhi\b",
        r"\bwithin \d+ (minute|min|hour|hr)", r"\b\d+ (ghante|minute) (mein|me)\b",
        r"\btoday only\b", r"\blast (chance|warning)\b", r"\bexpir(e|es|ing|ed)\b",
        r"\bjaldi\b", r"\bdeadline\b", r"\b24 ?hr", r"\bbefore \d+ ?(am|pm)\b",
    ),
    "secrecy": (
        r"\b(do ?n.?t|dont|do not) (tell|inform|discuss|share with)\b",
        r"\bkisi ko (mat|na) bat(a|ao|aiye)", r"\bkisi se baat (mat|na) k",
        r"\bconfidential\b", r"\bkeep (this|it) (secret|between us)\b",
        r"\bfamily (ko|se) (mat|na)\b", r"\bstay on the (call|line)\b",
        r"\bphone (band|disconnect) (mat|na) k", r"\bakele\b",
    ),
    "credential_request": (
        r"\botp\b", r"\bone.?time.?password\b", r"\b(upi )?pin\b", r"\bcvv\b",
        r"\bpassword\b", r"\b(6|four|six).?digit code\b", r"\bcard (number|details)\b",
        r"\baadhaar (number|card)\b", r"\bshare .{0,18}(otp|pin|code)\b",
        r"\botp (bat|bhej|share) ", r"\bnet ?banking (id|login)\b",
    ),
    "remote_access": (
        r"\banydesk\b", r"\bteam ?viewer\b", r"\bquick ?support\b", r"\brust ?desk\b",
        r"\bscreen ?(share|sharing|record)\b", r"\bremote (access|control|desktop)\b",
        r"\binstall .{0,24}(app|application|apk)\b", r"\bapk\b",
        r"\bapp install k(ar|ij)", r"\bscreen dikha",
    ),
    "payment_redirect": (
        r"\bsafe account\b", r"\bverification (account|charge|fee|deposit)\b",
        r"\btransfer .{0,20}(account|upi)\b", r"\b(paise|paisa) .{0,16}(bhej|transfer|daal)",
        r"\bupi (id|address)\b", r"\b@(ok|y|i)bl?\b", r"\bqr code\b",
        r"\bprocessing fee\b", r"\brefundable (deposit|amount)\b",
        r"\bclick .{0,16}(link|here)\b", r"\bhttps?://", r"\bbit\.ly\b",
        r"\bclearance (fee|charge)\b", r"\bcustoms duty\b",
    ),
    "reward_lure": (
        r"\b(lottery|lucky draw|prize|jackpot)\b", r"\bguaranteed (return|profit)\b",
        r"\b(cashback|refund) .{0,16}(claim|pending)\b", r"\bdouble your money\b",
        r"\bwork from home .{0,20}(earn|income)\b", r"\bdaily (income|earning)\b",
        r"\b(inaam|lottery jeet)\b", r"\bpart.?time job\b", r"\binvest(ment)? plan\b",
        r"\bselected for\b",
    ),
}

_COMPILED: dict[str, tuple[re.Pattern, ...]] = {
    t: tuple(re.compile(p, re.IGNORECASE | re.UNICODE) for p in pats)
    for t, pats in RULES.items()
}
assert set(_COMPILED) <= set(TACTICS), set(_COMPILED) - set(TACTICS)


def tag(text: str) -> list[str]:
    """Return the tactics whose patterns occur in `text`, in TACTICS order."""
    low = (text or "").lower()
    return [t for t in TACTICS if t in _COMPILED and any(p.search(low) for p in _COMPILED[t])]


def tag_with_spans(text: str) -> tuple[list[str], list[dict]]:
    """Tactics plus the character spans that matched, for UI highlighting.

    The spans stay ON THE DEVICE. They are returned here because the customer's
    own phone view highlights them; they are never part of the bank envelope.
    """
    low = (text or "").lower()
    found, spans = [], []
    for t in TACTICS:
        if t not in _COMPILED:
            continue
        hit = False
        for p in _COMPILED[t]:
            for m in p.finditer(low):
                hit = True
                spans.append({"start": m.start(), "end": m.end(), "tactic": t,
                              "match": text[m.start():m.end()]})
        if hit:
            found.append(t)
    spans.sort(key=lambda s: (s["start"], -s["end"]))
    return found, spans


def tag_many(texts: Iterable[str]) -> list[list[str]]:
    return [tag(t) for t in texts]


def rules_as_json() -> dict:
    return {"note": "hand-written rules, not learned; see aegisx/tactic_rules.py",
            "rules": {k: list(v) for k, v in RULES.items()}}
