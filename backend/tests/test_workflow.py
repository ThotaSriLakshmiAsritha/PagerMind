from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.evaluation import summarize, wilson
from backend.app.text import normalize_log_template
from backend.app.hindsight_adapter import MemoryErrorResponse
from backend.app.synthetic_data import ALERTS, SEEDS

client = TestClient(main.app)
sample = {k: ALERTS[0][k] for k in ["alert", "logs"]}
review = {
    "alert": "Batch delay",
    "logs": "orange batch clock skew",
    "root_cause": "Clock drift",
    "resolution": "Corrected fictional batch clock",
    "approved": True,
}


@pytest.fixture
def provider(monkeypatch):
    store = list(SEEDS)

    async def recall(query):
        return store.copy()

    backend = AsyncMock()
    backend.recall.side_effect = recall
    backend.retain.side_effect = store.append
    backend.bank = "isolated"
    monkeypatch.setattr(main, "memory", backend)
    return backend


@pytest.mark.parametrize(
    "override",
    [
        {"logs": "   "},
        {"alert": "x" * 141},
        {"mode": "fake"},
        {"logs": "x" * 1501},
        {"service": "live"},
    ],
)
def test_validation(override, provider):
    assert client.post("/api/analyze", json=sample | override).status_code == 422
    provider.recall.assert_not_called()


def test_baseline_isolated(provider):
    data = client.post("/api/analyze", json=dict(**sample, mode="baseline")).json()
    provider.recall.assert_not_called()
    assert data["baseline"]["evidence"] == [] and data["memory"] is None


def test_supporting_records_only(provider):
    data = client.post("/api/analyze", json=sample).json()
    from backend.app.service import recall_query

    provider.recall.assert_awaited_once_with(recall_query(sample["alert"], sample["logs"]))
    memory = data["memory"]
    assert memory["hypotheses"][0] == SEEDS[0].root_cause
    assert data["baseline"]["hypotheses"][0] != memory["hypotheses"][0]
    assert {r["incident_id"] for r in memory["evidence"]} == {"INC-097", "INC-104"}
    assert memory["approval_required"] and not memory["escalation"]
    assert memory["evidence"][0]["failed_fix"]
    assert all("cache" not in step for step in memory["next_steps"])


def test_unavailable(provider):
    provider.recall.side_effect = MemoryErrorResponse("Offline")
    provider.retain.side_effect = MemoryErrorResponse("Offline")
    result = client.post("/api/analyze", json=sample).json()
    assert result["error"] and result["memory"] is None and result["baseline"]
    assert client.post("/api/resolutions", json=review).status_code == 503
    from backend.app import evaluation
    from backend.tests.conftest import FakeMemory

    evaluation.Memory = lambda bank_id: FakeMemory(bank_id, fail=True)
    assert client.get("/api/evaluation").json()["systems"] is None


def test_empty_bank_and_conflicting_history(provider):
    provider.recall.side_effect = None
    for records in (
        [],
        [SEEDS[0], SEEDS[1].model_copy(update={"root_cause": "Different cause"})],
    ):
        provider.recall.return_value = records
        result = client.post("/api/analyze", json=sample).json()["memory"]
        assert result["escalation"] and result["uncertainty"] == "High"


def test_approval_then_repeat(provider):
    request = {k: review[k] for k in ("alert", "logs")}
    first = client.post("/api/analyze", json=request).json()
    assert first["baseline"]["escalation"] and first["memory"]["escalation"]
    for approval, status in [(False, 403), ("yes", 422)]:
        assert (
            client.post(
                "/api/resolutions", json=dict(review, approved=approval)
            ).status_code
            == status
        )
    provider.retain.assert_not_called()
    saved = client.post("/api/resolutions", json=review).json()
    again = client.post("/api/analyze", json=request).json()
    assert again["baseline"] == first["baseline"]
    assert again["memory"]["evidence"][0]["incident_id"] == saved["incident_id"]
    assert again["memory"]["hypotheses"][0] == "Clock drift"


def test_metrics(provider):
    data = client.get("/api/evaluation").json()
    assert data["error"] is None and len(data["cases"]) >= 20
    systems = data["systems"]
    assert set(systems) == {"no_memory", "keyword_rag", "hindsight"}
    # Every memory system must beat no memory on exact causes and never be confidently wrong.
    # (Offline matcher plus the cause-signature gate: only confirmed repeats answer.)
    assert systems["no_memory"]["top_cause"]["passed"] == 0
    for name in ("keyword_rag", "hindsight"):
        assert systems[name]["top_cause"]["passed"] >= 5
        assert systems[name]["confident_wrong"]["passed"] == 0
    assert data["bank_id"].startswith("pm-eval-")
    assert wilson(0, 0) is None and wilson(5, 5)[1] == 100
    assert summarize([])["latency_ms"]["p50"] is None


def test_learning_curve_is_measured_not_modeled(provider):
    curve = client.get("/api/evaluation/learning-curve").json()
    assert curve["error"] is None and curve["total_incidents"] == 20
    assert "mttr" not in str(curve).lower()
    first = curve["steps"][0]
    assert first["seen_before"] is False and first["hindsight"]["evidence"] == []
    assert curve["systems"]["hindsight"]["final_accuracy"] > curve["systems"]["no_memory"]["final_accuracy"]


def test_same_failure_reworded_keeps_one_id():
    a = main.incident_id("Batch delay", "12:00:01 orange batch clock skew", "Clock drift")
    b = main.incident_id("Batch delay", "13:45:09 orange batch clock skew", "clock drift ")
    assert a == b


def test_tls_alert_is_not_a_queue_problem():
    from backend.app.models import Alert
    from backend.app.service import diagnose

    result = diagnose(Alert(alert="Webhook TLS handshake failed", logs="tls verify failed partner webhook endpoint"))
    assert result.families == ["tls"]
    assert "Expired or untrusted TLS certificate" in result.hypotheses


def test_failed_fix_warning_surfaces(provider):
    memory = client.post("/api/analyze", json=sample).json()["memory"]
    assert any("INC-104" in w for w in memory["failed_fix_warnings"])
    assert memory["evidence_tier"] in ("verified_repeat", "similar_precedent")


def test_heldout_set_runs_separately(provider):
    data = client.get("/api/evaluation?set=heldout").json()
    assert data["set"] == "heldout" and data["error"] is None
    assert data["kinds"] == {"reworded": 13, "negative": 3}
    fam = data["systems"]["no_memory"]["family"]
    assert fam["total"] == 15 and fam["ci95"] is not None
    assert client.get("/api/evaluation?set=bogus").status_code == 422


def test_cause_key_and_supersedes_are_stored(provider):
    body = dict(review, cause_key="clock_drift", supersedes="INC-ABC123")
    saved = client.post("/api/resolutions", json=body).json()
    record = provider.retain.call_args.args[0]
    assert record.cause_key == "clock_drift" and record.supersedes == "INC-ABC123"
    assert record.incident_id == saved["incident_id"]
    assert client.post("/api/resolutions", json=dict(review, cause_key="Bad Key!")).status_code == 422


def test_superseded_record_is_ignored():
    from backend.app.models import Alert
    from backend.app.service import diagnose

    old = SEEDS[0].model_copy(update={"root_cause": "Old wrong cause"})
    new = SEEDS[1].model_copy(update={"incident_id": "INC-NEW999", "supersedes": old.incident_id, "source": "review"})
    r = diagnose(Alert(alert="Checkout slow", logs="db_pool acquire timeout, settlement worker holds idle connections"), [old, new])
    assert [e.incident_id for e in r.evidence] == ["INC-NEW999"] and not r.escalation


def test_cause_signature_gate():
    from backend.app.models import Alert
    from backend.app.service import diagnose

    pool = SEEDS[0].model_copy(update={"similarity": 0.8})
    # Same symptom, cause evidence absent: shown as not confirmed, escalated, with the confirming check.
    same_symptom = diagnose(Alert(alert="Checkout slow", logs="db_pool acquire timeout active 50/50\nslow analytics query holds 45 connections"), [pool])
    assert same_symptom.escalation and same_symptom.evidence_tier == "unconfirmed"
    assert same_symptom.hypotheses[0] == pool.root_cause and same_symptom.confirmed_by is None
    assert "settlement lease" in same_symptom.next_steps[0]
    # Words of the pattern in different lines do not confirm.
    split = diagnose(Alert(alert="Checkout slow", logs="db_pool acquire timeout settlement\nleases look fine"), [pool])
    assert split.escalation
    # The pattern in one line confirms, after normalization (timestamps, case).
    hit = diagnose(Alert(alert="Checkout slow", logs="2026-12-20T03:11:42Z WARN Settlement worker kept 40 LEASES open\ndb_pool acquire timeout"), [pool])
    assert not hit.escalation and hit.confirmed_by == "settlement lease" and hit.evidence_tier == "verified_repeat"


def test_suggested_signature_and_reviewer_override(provider):
    from backend.app.service import suggest_signature

    assert suggest_signature("Missing font bundle in the receipt renderer", "receipt renderer waiting for font bundle") == ["font bundle receipt"]
    body = dict(sample, approved=True, root_cause="Settlement worker holds idle connections",
                resolution="Released idle settlement leases.", cause_signature=["settlement idle"])
    assert client.post("/api/resolutions", json=body).status_code == 200
    body["cause_signature"] = ["x" * 81]
    assert client.post("/api/resolutions", json=body).status_code == 422
    suggested = client.post("/api/signature/suggest", json={"root_cause": "Missing font bundle", "logs": "font bundle missing"}).json()
    assert suggested == {"cause_signature": ["font bundle"]}


def test_recall_query_keeps_alert_and_three_most_error_like_lines_in_order():
    from backend.app.service import recall_query

    logs = "10:00:00 INFO started\n10:00:01 WARN slow\n10:00:02 ERROR pool full\n10:00:03 INFO ok\n10:00:04 ERROR 503\n10:00:05 WARN lag"
    q = recall_query("Checkout slow", logs)
    assert q.startswith("Checkout slow") and "started" not in q and " ok" not in q
    assert q.index("slow") < q.index("pool full") < q.index("503")
    assert "lag" not in q  # only three lines: two ERRORs and the first WARN
    assert recall_query("A b c", "plain line one\nplain line two") .endswith("plain line one plain line two")
