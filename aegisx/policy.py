"""Cost-sensitive action selection.

A single threshold answers the wrong question. The bank does not choose between
"fraud" and "not fraud"; it chooses between four actions with different costs,
and for APP scams the interesting one is the COOLING-OFF HOLD. Money leaving on
a UPI rail is recoverable for minutes, not days, so a hold that delays a scam
payment by thirty minutes recovers most of it -- while the same hold on an
innocent customer paying their landlord is the most annoying thing the bank can
do short of blocking them.

So: for each action compute the expected cost in rupees and take the argmin.

    E[C(a)] = P(scam) * L_scam(a) + (1 - P(scam)) * L_legit(a)

EVERY number in COSTS is an assumption with no published source. They are the
right place to attack this work, which is why scripts/06_policy.py sweeps them
and reports how the action mix and the money figure move.

BASE-RATE CORRECTION
The simulator over-samples victims so that the test fold contains enough scam
payments to measure anything (see simulator ASSUMPTIONS). Ranking metrics
(PR-AUC, recall at fixed FPR) are unaffected by that, but rupee figures are not.
`prior_shift` maps a model probability trained at the simulated base rate to the
probability implied by a stated real-world base rate, so money is never quoted
at the inflated prior.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ACTIONS: tuple[str, ...] = ("approve", "verify", "hold", "block")

ACTION_LABELS = {
    "approve": "Approve",
    "verify": "Step-up verification",
    "hold": "Cooling-off hold",
    "block": "Block",
}


@dataclass(frozen=True)
class CostModel:
    """Costs in rupees. All GUESSES; all swept."""
    # friction imposed on a GENUINE payment by each action
    friction_approve: float = 0.0
    friction_verify: float = 25.0      # an OTP/biometric step: seconds of delay
    friction_hold: float = 400.0       # 30-min delay + a call: real annoyance
    friction_block: float = 2500.0     # failed payment + complaint + churn risk

    # effectiveness of each action against a REAL scam
    p_stopped_by_verify: float = 0.25  # a coerced victim often completes the step
    p_recovered_if_held: float = 0.80  # funds frozen during the cooling-off window
    p_stopped_by_block: float = 0.99

    # residual cost of a scam the bank DID stop (ops handling, the customer's time)
    ops_cost_scam_stopped: float = 150.0

    def loss_scam(self, amount: np.ndarray) -> dict[str, np.ndarray]:
        a = np.asarray(amount, dtype=float)
        return {
            "approve": a,
            "verify": (1 - self.p_stopped_by_verify) * a
                      + self.p_stopped_by_verify * self.ops_cost_scam_stopped,
            "hold": (1 - self.p_recovered_if_held) * a
                    + self.p_recovered_if_held * self.ops_cost_scam_stopped,
            "block": (1 - self.p_stopped_by_block) * a
                     + self.p_stopped_by_block * self.ops_cost_scam_stopped,
        }

    def loss_legit(self, amount: np.ndarray) -> dict[str, np.ndarray]:
        n = np.ones(len(np.atleast_1d(amount)), dtype=float)
        return {
            "approve": n * self.friction_approve,
            "verify": n * self.friction_verify,
            "hold": n * self.friction_hold,
            "block": n * self.friction_block,
        }

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def prior_shift(p: np.ndarray, p_train: float, p_real: float) -> np.ndarray:
    """Re-prior a probability from the training base rate to a real base rate.

    Standard odds correction:  odds_real = odds_model * (p_real/(1-p_real)) * ((1-p_train)/p_train)
    """
    p = np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)
    odds = p / (1 - p)
    f = (p_real / (1 - p_real)) * ((1 - p_train) / p_train)
    o = odds * f
    return o / (1 + o)


@dataclass
class PolicyResult:
    actions: np.ndarray
    expected_costs: np.ndarray          # (n, 4)
    summary: dict = field(default_factory=dict)


def decide(p_scam: np.ndarray, amount: np.ndarray, costs: CostModel = CostModel()) -> PolicyResult:
    p = np.clip(np.asarray(p_scam, dtype=float), 0.0, 1.0)
    a = np.asarray(amount, dtype=float)
    ls, ll = costs.loss_scam(a), costs.loss_legit(a)
    E = np.column_stack([p * ls[act] + (1 - p) * ll[act] for act in ACTIONS])
    idx = np.argmin(E, axis=1)
    return PolicyResult(actions=np.array([ACTIONS[i] for i in idx]), expected_costs=E)


def evaluate_policy(p_scam: np.ndarray, amount: np.ndarray, y_true: np.ndarray,
                    costs: CostModel = CostModel(),
                    n_customers: int | None = None) -> dict:
    """Realised outcome of the policy, in rupees and in customer friction.

    `money_saved` is measured against the APPROVE-EVERYTHING counterfactual,
    which is the honest comparison: it is what happens with no intervention.
    """
    res = decide(p_scam, amount, costs)
    y = np.asarray(y_true).astype(int)
    a = np.asarray(amount, dtype=float)
    act = res.actions

    stopped_p = {"approve": 0.0, "verify": costs.p_stopped_by_verify,
                 "hold": costs.p_recovered_if_held, "block": costs.p_stopped_by_block}
    friction = {"approve": costs.friction_approve, "verify": costs.friction_verify,
                "hold": costs.friction_hold, "block": costs.friction_block}

    sp = np.array([stopped_p[x] for x in act])
    fr = np.array([friction[x] for x in act])

    scam = y == 1
    loss_with_policy = float((a[scam] * (1 - sp[scam])).sum()
                             + (sp[scam] * costs.ops_cost_scam_stopped).sum())
    loss_no_policy = float(a[scam].sum())
    friction_cost = float(fr[~scam].sum())

    mix = {x: int((act == x).sum()) for x in ACTIONS}
    mix_legit = {x: int(((act == x) & ~scam).sum()) for x in ACTIONS}
    mix_scam = {x: int(((act == x) & scam).sum()) for x in ACTIONS}

    n_legit = int((~scam).sum())
    holds_or_blocks_legit = mix_legit["hold"] + mix_legit["block"]
    per_1000 = (holds_or_blocks_legit / max(1, n_legit)) * 1000.0

    return {
        "n": int(len(y)), "n_scam": int(scam.sum()), "n_legit": n_legit,
        "money_at_risk": round(loss_no_policy, 2),
        "money_lost_with_policy": round(loss_with_policy, 2),
        "money_saved": round(loss_no_policy - loss_with_policy, 2),
        "friction_cost_on_genuine": round(friction_cost, 2),
        "net_benefit": round(loss_no_policy - loss_with_policy - friction_cost, 2),
        "scam_value_stopped_pct": round(
            100.0 * (loss_no_policy - loss_with_policy) / max(1.0, loss_no_policy), 2),
        "action_mix": mix,
        "action_mix_on_genuine": mix_legit,
        "action_mix_on_scam": mix_scam,
        "false_holds_or_blocks_per_1000_genuine": round(per_1000, 3),
        "scam_recall_action_not_approve": round(
            float((act[scam] != "approve").mean()) if scam.any() else 0.0, 4),
        "costs": costs.to_dict(),
    }
