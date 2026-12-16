import asyncio
import json
from unittest.mock import AsyncMock

import httpx2
import pytest
from fastapi.testclient import TestClient

from backend.app import main, postmortem
from backend.app.models import ResolveIncidentRequest
from backend.app.synthetic_data import SEEDS

client = TestClient(main.app)


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("PAGERMIND_QUEUE_PATH", str(tmp_path / "queue.json"))
    monkeypatch.setenv("PAGERMIND_MODELS_PATH", str(tmp_path / "models.json"))

    store = list(SEEDS)

    async def recall(query):
        return store.copy()

    backend = AsyncMock()
    backend.recall.side_effect = recall
    backend.retain.side_effect = store.append
    backend.bank = "isolated-learning"
    backend.supports_reflect = False
    monkeypatch.setattr(main, "memory", backend)
    return backend, store


def test_auto_postmortem_and_review_queue_approve_and_reject(isolated_storage):
    backend, _ = isolated_storage
    novel_alert = {
        "alert": "Webhook TLS handshake failed",
        "logs": "15:04:11 ERROR tls verify failed • partner webhook endpoint\n15:04:12 WARN  truststore certificate bundle expired • code=CERT_EXPIRED",
    }

    before = client.post("/api/analyze", json=novel_alert).json()
    assert before["memory"]["escalation"] is True

    # Auto-synthesize post-mortem into pending queue
    draft_resp = client.post("/api/incidents/resolve", json=novel_alert)
    assert draft_resp.status_code == 200
    draft = draft_resp.json()
    assert draft["status"] == "pending"
    assert draft["generated_by"] == "rules"

    # Rejecting a second draft prevents retention
    rejected_draft = client.post("/api/incidents/resolve", json=novel_alert).json()
    rej = client.post(f"/api/memory/{rejected_draft['draft_id']}/reject")
    assert rej.status_code == 200
    assert rej.json()["draft"]["status"] == "rejected"
    assert client.post(f"/api/memory/{rejected_draft['draft_id']}/approve").status_code == 409
    backend.retain.assert_not_called()

    # Approving with curator edit retains into memory and enables recall
    approved = client.post(
        f"/api/memory/{draft['draft_id']}/approve",
        json={"root_cause": "Expired partner TLS root CA in truststore"},
    )
    assert approved.status_code == 200
    body = approved.json()
    assert body["retained"] is True
    assert body["draft"]["status"] == "edited"
    backend.retain.assert_awaited_once()

    # Re-analyzing the same novel alert now recalls the retained incident
    after = client.post("/api/analyze", json=novel_alert).json()
    assert after["memory"]["escalation"] is False
    assert after["memory"]["hypotheses"][0] == "Expired partner TLS root CA in truststore"
    assert after["memory"]["evidence"][0]["incident_id"] == body["incident_id"]


def test_postmortem_uses_groq_when_key_present(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-token")

    def handler(request):
        return httpx2.Response(
            200,
            json={
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary": "Groq synthesized post-mortem.",
                                    "root_cause": "Expired partner TLS cert",
                                    "contributing_factors": ["Missing cert expiry alert"],
                                    "what_worked": ["Rotated truststore bundle"],
                                    "failed_fix": "Restarting pods did not fix TLS",
                                    "resolution": "Rotated the partner TLS CA bundle.",
                                    "prevention_actions": ["Alert 14 days before cert expiry"],
                                }
                            )
                        },
                    }
                ],
            },
        )

    draft = asyncio.run(
        postmortem.synthesize_postmortem(
            ResolveIncidentRequest(
                alert="Webhook TLS handshake failed",
                logs="tls verify failed truststore certificate expired",
            ),
            transport=httpx2.MockTransport(handler),
        )
    )
    assert draft.generated_by == "groq"
    assert draft.root_cause == "Expired partner TLS cert"
    assert draft.failed_fix == "Restarting pods did not fix TLS"


def test_mental_models_hybrid_consolidation_and_native_reflect(isolated_storage):
    backend, _ = isolated_storage

    # Fallback consolidation when Hindsight LLM is 'none'
    resp = client.get("/api/memory/models")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert len(data["models"]) == 2
    main_model = data["models"][0]
    assert main_model["source"] == "rules_consolidation"
    assert "INC-104" in main_model["evidence_ids"]
    assert main_model["avoid_actions"]

    # Native Hindsight reflect path when server LLM is active
    backend.supports_reflect = True
    backend.configure_bank = AsyncMock(return_value=True)
    backend.sync_native_mental_models = AsyncMock(
        return_value=[
            {
                "id": "mm-payment-patterns",
                "name": "Payment Service Failure Patterns",
                "content": "Settlement worker idle connections cause pool saturation.",
                "updated_at": "2026-12-17T00:00:00Z",
            }
        ]
    )
    refreshed = client.post("/api/memory/reflect")
    assert refreshed.status_code == 200
    ref_data = refreshed.json()
    assert ref_data["reflected"] is True
    assert ref_data["models"][0]["source"] == "hindsight_reflect"
    assert "Settlement worker" in ref_data["models"][0]["summary"]


def test_service_attaches_reflect_summary_when_supported(isolated_storage):
    backend, _ = isolated_storage
    backend.supports_reflect = True
    backend.reflect = AsyncMock(
        return_value="INC-104 and INC-097 point to settlement worker idle leases; avoid cache flush."
    )
    resp = client.post(
        "/api/analyze",
        json={
            "alert": "Checkout latency spike",
            "logs": "db_pool acquire timeout active 50/50 worker=settlement",
        },
    )
    assert resp.status_code == 200
    mem = resp.json()["memory"]
    assert mem["reflect_summary"] == (
        "INC-104 and INC-097 point to settlement worker idle leases; avoid cache flush."
    )


def test_learning_curve_shows_mttr_and_accuracy_improvement():
    resp = client.get("/api/evaluation/learning-curve")
    assert resp.status_code == 200
    curve = resp.json()
    assert curve["simulated"] is True
    assert curve["total_incidents"] == 20
    assert len(curve["steps"]) == 20
    assert curve["memory_avg_mttr"] < curve["baseline_avg_mttr"]
    assert curve["mttr_reduction_pct"] > 40.0
    assert curve["memory_final_accuracy"] > curve["baseline_final_accuracy"]
    assert curve["steps"][0]["recalled_count"] == 0
    assert curve["steps"][-1]["recalled_count"] >= 1


def test_live_alert_stream_emit_and_sse():
    known = client.post("/api/stream/emit?novel=false").json()
    novel = client.post("/api/stream/emit?novel=true").json()
    assert known["novel"] is False and known["stream_id"].startswith("EVT-")
    assert novel["novel"] is True and novel["stream_id"].startswith("EVT-")

    with client.stream("GET", "/api/stream/alerts?interval=0.5&count=2") as stream:
        body = "".join(stream.iter_text())
    assert "event: alert" in body
    assert "EVT-" in body
