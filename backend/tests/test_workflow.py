from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.evaluation import metrics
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
    provider.recall.assert_awaited_once_with(sample["alert"] + "\n" + sample["logs"])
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
    assert client.get("/api/evaluation").json()["memory"] is None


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
    assert data["simulated"] and len(data["cases"]) == 8
    assert data["memory"]["hit"] == {"passed": 6, "total": 6}
    assert data["baseline"]["routing"] == {"passed": 8, "total": 8}
    assert metrics([{"hit": None, "correct": False, "routing": True}])["hit"] == {
        "passed": 0,
        "total": 0,
    }
