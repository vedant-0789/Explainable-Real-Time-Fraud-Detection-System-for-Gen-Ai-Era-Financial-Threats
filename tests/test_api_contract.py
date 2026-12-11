"""The API returns what the frontend actually reads.

WHY THIS FILE EXISTS
--------------------
The v0 prototype's frontend read `fraud_probability` and `verdict`, neither of
which the API ever returned, and nobody noticed because nothing checked. We
then reproduced the same class of bug in the rebuild: the simulator screen read
`decision.status`, which that endpoint does not send, and one undefined property
blanked the entire page in the browser.

TypeScript cannot catch this. Types describe what we BELIEVE crosses the
network; only a test that calls the real endpoint can check what does. So every
field the frontend depends on is named here explicitly. If a response shape
changes, this fails instead of the demo.

The field lists are deliberately written out rather than generated from the
Pydantic models -- generating them from the server would only prove the server
agrees with itself.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("AEGISX_ENV", "development")
os.environ.setdefault("AEGISX_DEMO_PASSWORD", "test-password-not-a-secret")

from backend.app.main import app  # noqa: E402

PASSWORD = os.environ["AEGISX_DEMO_PASSWORD"]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _token(client, email: str) -> str:
    r = client.post("/api/auth/login", data={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def analyst(client):
    return {"Authorization": f"Bearer {_token(client, 'analyst@aegisx.demo')}"}


@pytest.fixture(scope="module")
def admin(client):
    return {"Authorization": f"Bearer {_token(client, 'admin@aegisx.demo')}"}


def has_fields(obj: dict, fields: set[str], where: str) -> None:
    missing = fields - set(obj)
    assert not missing, f"{where} is missing {sorted(missing)}; frontend reads these"


# --------------------------------------------------------------- shapes

def test_health_shape(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    has_fields(r.json(), {"status", "env", "database", "artifacts",
                          "configuration_warnings", "disclaimer"}, "health")


def test_attack_response_matches_what_the_simulator_screen_reads(client):
    r = client.post("/api/simulate/attack", json={"scenario": "digital_arrest"})
    assert r.status_code == 200, r.text
    d = r.json()
    has_fields(d, {"scenario", "title", "summary", "customer", "conversation",
                   "payment", "decision", "explanation", "is_simulated"}, "attack")
    has_fields(d["conversation"], {"id", "score", "tactics", "timeline",
                                   "ended_at", "transcript_left_device"}, "conversation")
    has_fields(d["payment"], {"id", "amount", "payee_id", "status"}, "payment")

    # This is the exact bug that blanked the page: `status` lives on `payment`,
    # not on `decision`. Asserted in both directions so neither side drifts.
    assert "status" not in d["decision"], (
        "decision.status reappeared; the simulator screen reads payment.status"
    )
    has_fields(d["decision"], {"risk_score", "risk_band", "action", "expected_costs",
                               "counterfactual", "conversation_envelope",
                               "customer_warning", "evidence_guard"}, "decision")
    has_fields(d["decision"]["counterfactual"],
               {"p_with_conversation", "p_without_conversation", "action_with",
                "action_without", "changed", "statement"}, "counterfactual")
    has_fields(d["decision"]["conversation_envelope"],
               {"conv_present", "conv_score", "conv_age_minutes", "conv_count_72h",
                "tactics"}, "envelope")
    has_fields(d["decision"]["evidence_guard"],
               {"applied", "model_score", "score_used", "why"}, "evidence_guard")
    has_fields(d["explanation"], {"base_value", "contributions", "channel_totals"},
               "explanation")
    for c in d["explanation"]["contributions"]:
        has_fields(c, {"feature", "label", "value", "shap", "direction", "channel"},
                   "shap contribution")
        assert c["channel"] in {"payment", "conversation"}
    for t in d["conversation"]["timeline"]:
        has_fields(t, {"index", "speaker", "text", "cumulative_score", "tactics", "at"},
                   "timeline turn")


def test_payment_list_and_detail_shape(client, analyst):
    client.post("/api/simulate/attack", json={"scenario": "fake_bank_officer"})
    r = client.get("/api/payments?limit=5", headers=analyst)
    assert r.status_code == 200
    rows = r.json()
    assert rows, "expected seeded payments"
    for row in rows:
        has_fields(row, {"id", "customer_id", "created_at", "amount", "payee_id",
                         "payee_label", "risk_score", "risk_band", "action",
                         "status", "is_simulated", "scenario"}, "payment row")

    d = client.get(f"/api/payments/{rows[0]['id']}", headers=analyst).json()
    has_fields(d, {"explanation", "expected_costs", "conv_envelope", "features",
                   "case"}, "payment detail")


def test_dashboard_summary_shape(client, analyst):
    d = client.get("/api/dashboard/summary", headers=analyst).json()
    has_fields(d, {"payments_total", "by_action", "by_risk_band", "open_cases",
                   "escalated_cases", "value_withheld_inr", "conversations_total",
                   "conversations_high_risk", "analyst_feedback"}, "summary")


def test_results_endpoint_declares_what_is_missing(client):
    d = client.get("/api/meta/results").json()
    assert "_missing" in d, "the research page relies on _missing to avoid inventing numbers"
    assert isinstance(d["_missing"], list)


# --------------------------------------------------------------- privacy

def test_envelope_endpoint_ignores_a_transcript_if_one_is_sent(client):
    r = client.post("/api/conversations/envelope", json={
        "customer_id": "CUST000001", "score": 0.9,
        "tactics": ["authority_impersonation"], "channel": "call",
        "transcript": "this must never be stored",
    })
    assert r.status_code == 200, r.text
    assert r.json()["transcript_received"] is False


def test_no_transcript_column_exists_at_all(client):
    from backend.app.models import Conversation
    cols = {c.name for c in Conversation.__table__.columns}
    assert "transcript" not in cols
    assert "text" not in cols
    # local_excerpt is demo-only and must stay nullable, never required.
    assert Conversation.__table__.columns["local_excerpt"].nullable


# --------------------------------------------------------------- authz

def test_unauthenticated_cannot_list_payments(client):
    assert client.get("/api/payments").status_code == 401


def test_bad_password_is_rejected(client):
    r = client.post("/api/auth/login",
                    data={"username": "analyst@aegisx.demo", "password": "wrong"})
    assert r.status_code == 401


def test_analyst_cannot_block_or_escalate(client, analyst):
    pid = client.post("/api/simulate/attack",
                      json={"scenario": "digital_arrest"}).json()["payment"]["id"]
    for action in ("block", "escalate"):
        r = client.post(f"/api/payments/{pid}/case-action", headers=analyst,
                        json={"action": action, "disposition": "confirmed_scam"})
        assert r.status_code == 403, f"analyst was allowed to {action}"


def test_admin_can_escalate_and_it_freezes_the_account(client, admin):
    pid = client.post("/api/simulate/attack",
                      json={"scenario": "digital_arrest"}).json()["payment"]["id"]
    r = client.post(f"/api/payments/{pid}/case-action", headers=admin,
                    json={"action": "escalate", "disposition": "confirmed_scam"})
    assert r.status_code == 200, r.text
    assert r.json()["account_frozen"] is True


def test_analyst_cannot_reset_the_demo(client, analyst):
    assert client.post("/api/simulate/reset", headers=analyst).status_code == 403


# --------------------------------------------------------------- audit

def test_audit_chain_verifies(client, admin):
    d = client.get("/api/audit/verify", headers=admin).json()
    assert d["valid"] is True, d
    assert d["entries"] > 0


def test_audit_chain_detects_tampering(client, admin):
    """A tamper-EVIDENT log is only worth the test that proves it notices."""
    from backend.app.db import SessionLocal
    from backend.app.models import AuditEvent

    db = SessionLocal()
    try:
        row = db.query(AuditEvent).order_by(AuditEvent.id.desc()).first()
        assert row is not None
        original = row.payload_json
        row.payload_json = {"tampered": True}
        db.commit()

        assert client.get("/api/audit/verify", headers=admin).json()["valid"] is False

        row.payload_json = original
        db.commit()
        assert client.get("/api/audit/verify", headers=admin).json()["valid"] is True
    finally:
        db.close()


# --------------------------------------------------------------- timestamps

def test_every_timestamp_carries_a_timezone(client, analyst):
    """A naive ISO string is read by the browser as LOCAL time.

    SQLite drops tzinfo, so timestamps came back as "2026-12-10T14:58:36".
    `new Date(...)` treats that as local, which in IST put every payment 5h30m
    in the past: a live stream of payments made seconds ago displayed "6h ago".
    The values were right and only the serialisation was wrong, which is
    exactly the kind of bug that survives code review.
    """
    import datetime as dt

    def aware(value: str) -> bool:
        return dt.datetime.fromisoformat(value).tzinfo is not None

    attack = client.post("/api/simulate/attack",
                         json={"scenario": "investment_lure"}).json()
    assert aware(attack["conversation"]["ended_at"])
    for turn in attack["conversation"]["timeline"]:
        assert aware(turn["at"]), turn

    rows = client.get("/api/payments?limit=3", headers=analyst).json()
    for row in rows:
        assert aware(row["created_at"]), row

    convs = client.get("/api/conversations", headers=analyst).json()
    for c in convs:
        assert aware(c["ended_at"]), c


def test_a_fresh_payment_reads_as_recent(client, analyst):
    """The end-to-end version of the above: no clock arithmetic, just 'is it now'."""
    import datetime as dt

    client.post("/api/simulate/attack", json={"scenario": "digital_arrest"})
    row = client.get("/api/payments?limit=1", headers=analyst).json()[0]
    created = dt.datetime.fromisoformat(row["created_at"])
    age = (dt.datetime.now(dt.timezone.utc) - created).total_seconds()
    assert -60 < age < 300, (
        f"a payment just created reads as {age / 3600:.1f}h old; timezone handling is wrong"
    )


def test_research_page_key_paths_exist(client, admin):
    """The research page reads nested keys; a wrong path renders an em dash.

    A missing value and a wrong key path look identical on screen, so the
    conversation-detector table sat there showing dashes in every cell and
    read as "this has not been run yet". Assert the paths the page actually
    indexes, so a rename in a script breaks a test instead of silently
    emptying a table.
    """
    r = client.get("/api/meta/results", headers=admin)
    assert r.status_code == 200
    body = r.json()

    tm = body.get("text_model")
    if tm is None:
        pytest.skip("02_train_text.py has not been run in this checkout")

    assert "shipped_arm" in tm
    arms = tm["arms"]
    assert arms, "no training arms recorded"

    for name, arm in arms.items():
        m = arm["metrics"]
        assert isinstance(m["pr_auc"], float), f"{name}: metrics.pr_auc"
        assert "fpr_0.001" in m["recall_at_fpr"], f"{name}: metrics.recall_at_fpr"
        probe = m["probe"]
        assert "mean_score" in probe, f"{name}: metrics.probe.mean_score"
        assert "false_alarm_rate_at_0.5" in probe, f"{name}: probe false alarm key"

    # Panels added later read these; same failure mode if a script renames one.
    for section, keys in (
        ("language_probe", ("english", "hinglish", "devanagari")),
        ("channel_transfer", ("worst_misses", "interpretation",
                              "model_pr_auc_on_calls", "transfer_gap_pr_auc")),
        ("paraphrase_robustness", ("evasion_rate", "n_pairs", "examples")),
    ):
        data = body.get(section)
        if data is None:
            continue
        for k in keys:
            assert k in data, f"{section}.{k} is read by the research page"


def test_entry_document_is_never_cached_without_revalidation(client):
    """A cached index.html names asset hashes the next deploy deletes.

    Without Cache-Control the browser applies heuristic caching, and a
    redeploy then serves a shell pointing at files that are gone -- a white
    screen for anyone who visited before. Observed on the real deployment.
    """
    r = client.get("/")
    if r.status_code == 404:
        pytest.skip("frontend/dist not built in this checkout")
    cc = r.headers.get("cache-control", "")
    assert "no-cache" in cc or "no-store" in cc or "max-age=0" in cc, (
        f"index.html was served with Cache-Control: {cc!r}. It must be "
        f"revalidated on every load."
    )
