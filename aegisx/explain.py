"""Explanations for two audiences.

ANALYST -- SHAP over the fused model, plus a COUNTERFACTUAL that is computed,
not asserted. The claim "without that call this payment would be approved" is
produced by actually re-scoring the payment with the conversation channel set to
its no-contact state and re-running the policy. If the action does not change,
we say so. A counterfactual you did not verify is a guess with a confident voice.

CUSTOMER -- a short warning in the moment, built from the tactics the on-device
rule layer found. It names the tactic, contradicts the specific lie the scammer
told, and gives one concrete action. Generic warnings ("this may be a scam") are
what people click past; naming the lie is what breaks the script.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from aegisx.features import (
    CONVERSATION_FEATURES, HUMAN_NAMES, PAYMENT_FEATURES,
)
from aegisx.policy import ACTION_LABELS, CostModel, decide
from aegisx.tactics import TACTIC_LABELS

NO_CONTACT = {
    "conv_present": 0.0, "conv_score": 0.0, "conv_score_decayed": 0.0,
    "conv_count_72h": 0.0, "conv_critical_tactic_count": 0.0,
}


def conversation_absent(row: pd.DataFrame, window_hours: float = 72.0) -> pd.DataFrame:
    """The same payment, as it would have looked with no observed conversation."""
    r = row.copy()
    for k, v in NO_CONTACT.items():
        if k in r.columns:
            r[k] = v
    for c in r.columns:
        if c.startswith("tac_"):
            r[c] = 0.0
    if "log_conv_age_minutes" in r.columns:
        r["log_conv_age_minutes"] = float(np.log1p(window_hours * 60))
    return r


@dataclass
class Counterfactual:
    p_with: float
    p_without: float
    action_with: str
    action_without: str
    changed: bool
    statement: str


def counterfactual_without_conversation(model, row: pd.DataFrame, amount: float,
                                        feature_cols, costs: CostModel = CostModel(),
                                        ) -> Counterfactual:
    p1 = float(model.predict_proba(row[feature_cols])[0, 1])
    alt = conversation_absent(row)
    p0 = float(model.predict_proba(alt[feature_cols])[0, 1])
    a1 = decide(np.array([p1]), np.array([amount]), costs).actions[0]
    a0 = decide(np.array([p0]), np.array([amount]), costs).actions[0]
    if a1 != a0:
        stmt = (f"Without the conversation evidence this payment scores "
                f"{p0:.3f} and the policy would {ACTION_LABELS[a0].lower()}; "
                f"with it the score is {p1:.3f} and the action is "
                f"{ACTION_LABELS[a1].lower()}.")
    else:
        stmt = (f"The conversation evidence moved the score from {p0:.3f} to "
                f"{p1:.3f}, but the action is {ACTION_LABELS[a1].lower()} either "
                f"way. The conversation is not what drove this decision.")
    return Counterfactual(p1, p0, a1, a0, a1 != a0, stmt)


class ShapExplainer:
    def __init__(self, model, feature_cols, background: pd.DataFrame | None = None):
        import shap
        self.cols = list(feature_cols)
        self.model = model
        try:
            self.explainer = shap.TreeExplainer(model)
            self.kind = "tree"
        except Exception:
            bg = background[self.cols].iloc[:100] if background is not None else None
            self.explainer = shap.Explainer(
                lambda X: model.predict_proba(pd.DataFrame(X, columns=self.cols))[:, 1], bg)
            self.kind = "generic"

    def explain_row(self, row: pd.DataFrame, k: int = 8) -> dict:
        X = row[self.cols]
        sv = self.explainer.shap_values(X) if self.kind == "tree" else self.explainer(X).values
        sv = np.asarray(sv)
        if sv.ndim == 3:
            sv = sv[0, :, -1]
        elif sv.ndim == 2:
            sv = sv[0]
        base = self.explainer.expected_value
        if isinstance(base, (list, np.ndarray)):
            base = float(np.asarray(base).ravel()[-1])
        order = np.argsort(-np.abs(sv))[:k]
        contribs = [{
            "feature": self.cols[i],
            "label": HUMAN_NAMES.get(self.cols[i], self.cols[i]),
            "value": float(X.iloc[0, i]),
            "shap": float(sv[i]),
            "direction": "raises" if sv[i] > 0 else "lowers",
            "channel": "conversation" if self.cols[i] in CONVERSATION_FEATURES else "payment",
        } for i in order]
        conv_total = float(sum(sv[i] for i, c in enumerate(self.cols)
                               if c in CONVERSATION_FEATURES))
        pay_total = float(sum(sv[i] for i, c in enumerate(self.cols)
                              if c in PAYMENT_FEATURES))
        return {
            "base_value": float(base),
            "contributions": contribs,
            "channel_totals": {"payment": pay_total, "conversation": conv_total},
        }


# ---------------------------------------------------------------------------
# Customer-facing warning
# ---------------------------------------------------------------------------

# For each tactic: the lie it depends on, and the fact that breaks it.
_REBUTTAL: dict[str, dict[str, str]] = {
    "authority_impersonation": {
        "en": "No police officer, CBI official or bank employee will ever call you to demand a payment. Hang up and dial 1930.",
        "hi": "\u0915\u094b\u0908 \u092a\u0941\u0932\u093f\u0938, \u0938\u0940\u092c\u0940\u0906\u0908 \u092f\u093e \u092c\u0948\u0902\u0915 \u0905\u0927\u093f\u0915\u093e\u0930\u0940 \u092b\u094b\u0928 \u092a\u0930 \u092a\u0948\u0938\u0947 \u0928\u0939\u0940\u0902 \u092e\u093e\u0902\u0917\u0924\u093e\u0964 \u092b\u094b\u0928 \u0915\u093e\u091f\u0947\u0902 \u0914\u0930 1930 \u092a\u0930 \u0915\u0949\u0932 \u0915\u0930\u0947\u0902\u0964",
        "hinglish": "Koi police, CBI ya bank officer phone par paise nahi maangta. Phone kaatiye aur 1930 par call kijiye.",
    },
    "threat_of_penalty": {
        "en": "There is no such thing as a digital arrest. No one can arrest you over a phone or video call.",
        "hi": "\u0921\u093f\u091c\u093f\u091f\u0932 \u0905\u0930\u0947\u0938\u094d\u091f \u091c\u0948\u0938\u0940 \u0915\u094b\u0908 \u091a\u0940\u091c\u093c \u0928\u0939\u0940\u0902 \u0939\u094b\u0924\u0940\u0964 \u0915\u094b\u0908 \u092b\u094b\u0928 \u092f\u093e \u0935\u0940\u0921\u093f\u092f\u094b \u0915\u0949\u0932 \u092a\u0930 \u0917\u093f\u0930\u092b\u094d\u0924\u093e\u0930 \u0928\u0939\u0940\u0902 \u0915\u0930 \u0938\u0915\u0924\u093e\u0964",
        "hinglish": "Digital arrest koi cheez nahi hoti. Phone ya video call par koi giraftar nahi kar sakta.",
    },
    "urgency": {
        "en": "Real institutions give you days, not minutes. The hurry is the scam.",
        "hi": "\u0905\u0938\u0932\u0940 \u0938\u0902\u0938\u094d\u0925\u093e\u090f\u0902 \u0926\u093f\u0928 \u0926\u0947\u0924\u0940 \u0939\u0948\u0902, \u092e\u093f\u0928\u091f \u0928\u0939\u0940\u0902\u0964 \u091c\u0932\u094d\u0926\u092c\u093e\u091c\u0940 \u0939\u0940 \u0927\u094b\u0916\u093e \u0939\u0948\u0964",
        "hinglish": "Asli sansthaein din deti hain, minute nahi. Jaldbaazi hi dhokha hai.",
    },
    "secrecy": {
        "en": "Anyone who tells you not to speak to your family is stealing from you. Call someone you trust now.",
        "hi": "\u091c\u094b \u0915\u094b\u0908 \u0915\u0939\u0947 \u0915\u093f \u092a\u0930\u093f\u0935\u093e\u0930 \u0938\u0947 \u092c\u093e\u0924 \u0928 \u0915\u0930\u0947\u0902, \u0935\u0939 \u0920\u0917 \u0939\u0948\u0964 \u0905\u092d\u0940 \u0915\u093f\u0938\u0940 \u0905\u092a\u0928\u0947 \u0915\u094b \u092b\u094b\u0928 \u0915\u0930\u0947\u0902\u0964",
        "hinglish": "Jo kahe ki family se baat na karein, wahi thag hai. Abhi kisi apne ko phone kijiye.",
    },
    "credential_request": {
        "en": "No one legitimate needs your OTP or PIN. Sharing it authorises the payment yourself.",
        "hi": "\u0915\u093f\u0938\u0940 \u0938\u0939\u0940 \u0935\u094d\u092f\u0915\u094d\u0924\u093f \u0915\u094b \u0906\u092a\u0915\u093e OTP \u092f\u093e \u092a\u093f\u0928 \u0928\u0939\u0940\u0902 \u091a\u093e\u0939\u093f\u090f\u0964",
        "hinglish": "Kisi sahi vyakti ko aapka OTP ya PIN nahi chahiye. OTP dene ka matlab aap khud payment approve kar rahe hain.",
    },
    "remote_access": {
        "en": "Apps like AnyDesk let the caller operate your bank account. Uninstall it and hang up.",
        "hi": "AnyDesk \u091c\u0948\u0938\u0947 \u0910\u092a \u0915\u0949\u0932\u0930 \u0915\u094b \u0906\u092a\u0915\u093e \u092c\u0948\u0902\u0915 \u0916\u093e\u0924\u093e \u091a\u0932\u093e\u0928\u0947 \u0926\u0947\u0924\u0947 \u0939\u0948\u0902\u0964 \u0909\u0938\u0947 \u0939\u091f\u093e\u090f\u0902\u0964",
        "hinglish": "AnyDesk jaise app caller ko aapka bank account chalane dete hain. Use uninstall kijiye.",
    },
    "payment_redirect": {
        "en": "There is no such thing as a safe account. Money sent there is gone.",
        "hi": "\u0938\u0947\u092b \u0905\u0915\u093e\u0909\u0902\u091f \u091c\u0948\u0938\u093e \u0915\u0941\u0932 \u0928\u0939\u0940\u0902 \u0939\u094b\u0924\u093e\u0964 \u0935\u0939\u093e\u0901 \u092d\u0947\u091c\u0947 \u092a\u0948\u0938\u0947 \u0935\u093e\u092a\u0938 \u0928\u0939\u0940\u0902 \u0906\u0924\u0947\u0964",
        "hinglish": "Safe account jaisa kuch nahi hota. Wahan bheje paise wapas nahi aate.",
    },
    "reward_lure": {
        "en": "No real prize or investment asks you to pay first.",
        "hi": "\u0915\u094b\u0908 \u0905\u0938\u0932\u0940 \u0907\u0928\u093e\u092e \u092f\u093e \u0928\u093f\u0935\u0947\u0936 \u092a\u0939\u0932\u0947 \u092a\u0948\u0938\u0947 \u0928\u0939\u0940\u0902 \u092e\u093e\u0902\u0917\u0924\u093e\u0964",
        "hinglish": "Koi asli inaam ya investment pehle paise nahi maangta.",
    },
}

_HEAD = {
    "en": "Stop. This looks like a scam in progress.",
    "hi": "\u0930\u0941\u0915\u093f\u092f\u0947\u0964 \u092f\u0939 \u0927\u094b\u0916\u093e\u0927\u0921\u093c\u0940 \u0932\u0917 \u0930\u0939\u0940 \u0939\u0948\u0964",
    "hinglish": "Rukiye. Yeh scam lag raha hai.",
}
_ACT = {
    "en": "Do not pay yet. Wait 30 minutes and call your bank on the number printed on your card.",
    "hi": "\u0905\u092d\u0940 \u092a\u0948\u0938\u0947 \u0928 \u092d\u0947\u091c\u0947\u0902\u0964 30 \u092e\u093f\u0928\u091f \u0930\u0941\u0915\u0947\u0902 \u0914\u0930 \u0905\u092a\u0928\u0947 \u0915\u093e\u0930\u094d\u0921 \u092a\u0930 \u0932\u093f\u0916\u0947 \u0928\u0902\u092c\u0930 \u092a\u0930 \u092c\u0948\u0902\u0915 \u0915\u094b \u0915\u0949\u0932 \u0915\u0930\u0947\u0902\u0964",
    "hinglish": "Abhi paise na bhejein. 30 minute rukiye aur apne card par likhe number par bank ko call kijiye.",
}


def customer_warning(tactics: list[str], amount: float, payee_is_new: bool,
                     lang: str = "en") -> dict:
    """Short, specific, and in the customer's language.

    Order matters: the most script-breaking rebuttal goes first, because people
    read one line and then act.
    """
    lang = lang if lang in ("en", "hi", "hinglish") else "en"
    priority = ["secrecy", "threat_of_penalty", "authority_impersonation",
                "credential_request", "remote_access", "payment_redirect",
                "reward_lure", "urgency"]
    chosen = [t for t in priority if t in tactics][:2]
    return {
        "lang": lang,
        "headline": _HEAD[lang],
        "reasons": [{"tactic": t, "label": TACTIC_LABELS[t],
                     "rebuttal": _REBUTTAL[t][lang]} for t in chosen],
        "action": _ACT[lang],
        "amount": float(amount),
        "payee_is_new": bool(payee_is_new),
        "helpline": "1930",
    }
