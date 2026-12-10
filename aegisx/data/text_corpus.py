"""Build the coercion-detection corpus from verified sources.

WHY THIS FILE EXISTS, AND WHY IT DOES NOT USE THE DATASET'S OWN LABEL
---------------------------------------------------------------------
ScamShield (sidzzz07/scamshield-dataset, MIT, 85,680 rows) ships an `is_scam`
column. We inspected it on 2026-12-10 and do NOT use it, for three reasons:

  1. `is_scam = 1` includes 19,439 rows whose intent is "General Spam /
     Telemarketing" -- real-estate adverts, subscription renewal notices,
     COVID-era public-health spam. Those are spam, not APP scams. Training on
     `is_scam` produces a SPAM detector and reports it as a scam detector.
  2. The "UPI Fraud" intent is contaminated. Inspected samples are legitimate
     marketing ("Get up to Rs.1K assured cashback with OlaMoney Postpaid+",
     "Flipkart Axis Bank Credit Card, 5% Unlimited Cashback"). We EXCLUDE that
     intent entirely rather than train on a label we know to be wrong.
  3. The `head1_social_engineering` multi-label column is unusable: every one of
     the 69,286 training rows carries all five tactic labels. It carries no
     information, so AegisX derives tactic labels elsewhere (see tactic_rules.py)
     and never claims them as dataset ground truth.

OUR LABEL: `coercion` in {0, 1}
  1 = text whose purpose is to coerce or trick a person into a payment or into
      surrendering credentials, by impersonating an authority, threatening a
      penalty, demanding secrecy, or redirecting a payment.
  0 = everything else, INCLUDING marketing spam and telemarketing. A detector
      that fires on adverts is useless inside a bank: it would hold legitimate
      payments from customers who merely receive a lot of promotional SMS.

This makes the task strictly HARDER than the dataset's own framing, because the
19,439 spam rows move from the positive class to the negative class and the
model must separate "coercive" from merely "unsolicited".

SOURCES, with per-row provenance preserved in the `source` column so that every
metric can be reported per source (never pooled into one headline figure):
  uci_sms         UCI SMS Spam Collection, 5,574 msgs, CC BY 4.0, REAL.
  scamshield:*    per-row `source_dataset`, mixed real/synthetic (the
                  `Synthetic_Tier_C` rows are LLM-generated and flagged).
  authored_hn     70 author-written HARD NEGATIVES (data/authored/). Negatives
                  only, by policy -- see that file's `_policy` field.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
AUTHORED = ROOT / "data" / "authored"

# Intents we accept as coercive. Chosen by reading samples from each, 2026-12-10.
COERCIVE_INTENTS: frozenset[str] = frozenset({
    "Fake KYC",                   # "Your SBI YONO account will be blocked today" -- verified correct
    "Bank Account Freeze",        # "Digital arrest ho sakta hai" -- verified correct
    "OTP / Credential Theft",
    "Electricity Disconnection",
    "Traffic e-Challan",
    "Courier Scam",
    "Telegram Job",               # task/job fraud, leads to a payment
    "Loan Scam",
    "Lottery / Prize",            # advance-fee: pay a "processing fee" to claim
})

# Explicitly rejected, with the reason recorded for the paper.
REJECTED_INTENTS: dict[str, str] = {
    "UPI Fraud": "label contaminated: inspected samples are legitimate cashback/credit-card marketing",
}

# Treated as negatives even though the dataset calls them scams.
SPAM_AS_NEGATIVE: frozenset[str] = frozenset({"General Spam / Telemarketing"})
BENIGN_INTENTS: frozenset[str] = frozenset({"Legitimate / Benign"})

SYNTHETIC_SOURCES: frozenset[str] = frozenset({"Synthetic_Tier_C"})


@dataclass(frozen=True)
class CorpusReport:
    """Everything a reader needs to judge the corpus. Printed and saved to results/."""
    n_rows: int
    n_coercive: int
    by_source: dict[str, dict[str, int]]
    by_language: dict[str, dict[str, int]]
    rejected_intents: dict[str, str]
    dropped_rejected_rows: int
    dropped_duplicates: int
    synthetic_rows: int

    def to_dict(self) -> dict:
        return {
            "n_rows": self.n_rows,
            "n_coercive": self.n_coercive,
            "coercive_rate": round(self.n_coercive / max(1, self.n_rows), 4),
            "by_source": self.by_source,
            "by_language": self.by_language,
            "rejected_intents": self.rejected_intents,
            "dropped_rejected_rows": self.dropped_rejected_rows,
            "dropped_duplicates": self.dropped_duplicates,
            "synthetic_rows": self.synthetic_rows,
        }


def _load_uci() -> pd.DataFrame:
    """UCI SMS Spam. 'spam' here is marketing/smishing mix -> negative by our
    definition unless it is clearly coercive, which we do not attempt to relabel.
    We therefore take UCI ham as negatives and DROP UCI spam rather than guess."""
    p = RAW / "uci_sms" / "SMSSpamCollection"
    if not p.exists():
        return pd.DataFrame(columns=["text", "coercion", "source", "language", "is_synthetic"])
    rows = []
    for line in p.read_text(encoding="latin-1").splitlines():
        if not line.strip():
            continue
        label, _, text = line.partition("\t")
        if label.strip() == "ham":
            rows.append({"text": text.strip(), "coercion": 0,
                         "source": "uci_sms:ham", "language": "English", "is_synthetic": False})
    return pd.DataFrame(rows)


def _load_scamshield() -> pd.DataFrame:
    files = sorted((RAW / "scamshield").glob("*.parquet"))
    if not files:
        return pd.DataFrame(columns=["text", "coercion", "source", "language", "is_synthetic"])
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)

    keep = df["head2_scam_intent"].isin(
        COERCIVE_INTENTS | SPAM_AS_NEGATIVE | BENIGN_INTENTS
    )
    df = df[keep].copy()
    df["coercion"] = df["head2_scam_intent"].isin(COERCIVE_INTENTS).astype(int)
    df["source"] = "scamshield:" + df["source_dataset"].astype(str)
    df["is_synthetic"] = df["source_dataset"].isin(SYNTHETIC_SOURCES)
    return df[["text", "coercion", "source", "language", "is_synthetic"]]


def _load_authored_hard_negatives() -> pd.DataFrame:
    p = AUTHORED / "hard_negatives.json"
    if not p.exists():
        return pd.DataFrame(columns=["text", "coercion", "source", "language", "is_synthetic"])
    spec = json.loads(p.read_text(encoding="utf-8"))
    rows = []
    for group, body in spec["groups"].items():
        for text in body["items"]:
            rows.append({
                "text": text, "coercion": 0,
                "source": f"authored_hn:{group}",
                "language": "Mixed", "is_synthetic": False,
            })
    return pd.DataFrame(rows)


def _load_benign_training() -> pd.DataFrame:
    """Template-generated benign messages that carry scam-TOPIC vocabulary.

    These exist because of a measured failure: a model trained on the public
    corpora alone scored "Your parcel BD4471229IN is out for delivery today" at
    1.000 and "SBI aapse kabhi phone par OTP nahi maangega" at 0.951. The
    corpora contain KYC/parcel/OTP/EMI/challan words almost only inside scams,
    so the model learned topic. These rows supply the benign half of each topic.

    Negatives only, and disjoint from the held-out probe -- asserted in
    tests/test_corpus.py.
    """
    p = AUTHORED / "benign_training.json"
    if not p.exists():
        return pd.DataFrame(columns=["text", "coercion", "source", "language", "is_synthetic"])
    spec = json.loads(p.read_text(encoding="utf-8"))
    return pd.DataFrame([
        {"text": t, "coercion": 0, "source": "authored_benign_train",
         "language": "Mixed", "is_synthetic": False}
        for t in spec["items"]
    ])


def build_corpus(augment_benign: bool = True) -> tuple[pd.DataFrame, CorpusReport]:
    """Assemble the corpus. Deterministic: no sampling, no shuffling here.

    augment_benign=False reproduces the corpus-only arm reported in
    results/text_model.json as `arm_corpus_only`, which is the arm that exposed
    the topic-confounding failure.
    """
    scamshield_all = sorted((RAW / "scamshield").glob("*.parquet"))
    dropped_rejected = 0
    if scamshield_all:
        raw = pd.concat([pd.read_parquet(f, columns=["head2_scam_intent"]) for f in scamshield_all],
                        ignore_index=True)
        dropped_rejected = int(raw["head2_scam_intent"].isin(REJECTED_INTENTS).sum())

    parts = [_load_uci(), _load_scamshield(), _load_authored_hard_negatives()]
    if augment_benign:
        parts.append(_load_benign_training())
    df = pd.concat(parts, ignore_index=True)

    df["text"] = df["text"].astype(str).str.strip()
    df = df[df["text"].str.len() >= 8]

    before = len(df)
    # Near-duplicate guard: the Hinglish sources repeat sentences with different
    # metadata. Collapse on normalised text so a duplicate cannot straddle the
    # train/test boundary and inflate scores.
    df["_norm"] = df["text"].str.lower().str.replace(r"[^\w\s]", "", regex=True).str.replace(r"\s+", " ", regex=True)
    df = df.drop_duplicates(subset="_norm", keep="first").drop(columns="_norm").reset_index(drop=True)
    dropped_dupes = before - len(df)

    by_source: dict[str, dict[str, int]] = {}
    for src, g in df.groupby("source"):
        by_source[str(src)] = {"n": int(len(g)), "coercive": int(g["coercion"].sum())}
    by_language: dict[str, dict[str, int]] = {}
    for lang, g in df.groupby("language"):
        by_language[str(lang)] = {"n": int(len(g)), "coercive": int(g["coercion"].sum())}

    report = CorpusReport(
        n_rows=len(df),
        n_coercive=int(df["coercion"].sum()),
        by_source=by_source,
        by_language=by_language,
        rejected_intents=dict(REJECTED_INTENTS),
        dropped_rejected_rows=dropped_rejected,
        dropped_duplicates=dropped_dupes,
        synthetic_rows=int(df["is_synthetic"].sum()),
    )
    return df, report


def split_corpus(df: pd.DataFrame, seed: int = 0, test_frac: float = 0.2, val_frac: float = 0.1):
    """Stratified split by (coercion, source) so every source appears in every
    split and no source can dominate one side. The authored hard negatives are
    forced ENTIRELY into the test set: they are an evaluation probe, and training
    on them would hide the very failure mode they exist to expose."""
    from sklearn.model_selection import train_test_split

    probe = df[df["source"].str.startswith("authored_hn")].copy()
    pool = df[~df["source"].str.startswith("authored_hn")].copy()
    # authored_benign_train belongs in TRAIN only; it is a training aid, and
    # scoring it would flatter us with easy negatives we wrote ourselves.
    forced_train = pool[pool["source"] == "authored_benign_train"].copy()
    pool = pool[pool["source"] != "authored_benign_train"].copy()

    strat = pool["coercion"].astype(str) + "|" + pool["source"].astype(str)
    vc = strat.value_counts()
    strat = strat.where(strat.map(vc) >= 3, other="_rare")

    train, rest = train_test_split(pool, test_size=test_frac + val_frac,
                                   random_state=seed, stratify=strat)
    s2 = rest["coercion"].astype(str) + "|" + rest["source"].astype(str)
    vc2 = s2.value_counts()
    s2 = s2.where(s2.map(vc2) >= 2, other="_rare")
    val, test = train_test_split(rest, test_size=test_frac / (test_frac + val_frac),
                                 random_state=seed, stratify=s2)
    train = pd.concat([train, forced_train], ignore_index=True)
    test = pd.concat([test, probe], ignore_index=True)
    return (train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True))
