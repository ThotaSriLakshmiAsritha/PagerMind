"""Opt-in smoke test. Writes a fictional resolution to a new loopback-only test bank."""

import asyncio
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.hindsight_adapter import Memory
from backend.app.synthetic_data import SEEDS


@pytest.mark.skipif(
    os.getenv("PAGERMIND_LIVE_TEST") != "1", reason="local Hindsight opt-in"
)
def test_retained_outcome_survives_a_new_client(monkeypatch):
    bank = "pagermind-test-" + uuid4().hex[:12]
    monkeypatch.setenv("HINDSIGHT_BASE_URL", "http://127.0.0.1:8888")
    monkeypatch.setenv("HINDSIGHT_BANK_ID", bank)
    monkeypatch.delenv("HINDSIGHT_API_KEY", raising=False)
    monkeypatch.setattr(main, "memory", Memory())
    # Hindsight creates banks on the first retain. Start with an unrelated case.
    asyncio.run(main.memory.retain(SEEDS[0]))
    alert = {"alert": "Receipts delayed", "logs": "receipt renderer waiting font cache"}
    review = dict(
        **alert,
        approved=True,
        root_cause="Missing receipt font",
        resolution="Restored the synthetic font bundle.",
    )
    with TestClient(main.app) as client:
        before = client.post("/api/analyze", json=alert).json()
        assert before["memory"]["escalation"] and not before["memory"]["evidence"]
        saved = client.post("/api/resolutions", json=review)
        assert saved.status_code == 200
    monkeypatch.setattr(main, "memory", Memory())
    with TestClient(main.app) as client:
        after = client.post("/api/analyze", json=alert).json()
        assert before["baseline"] == after["baseline"]
        assert after["memory"]["hypotheses"] == [review["root_cause"]]
        assert (
            after["memory"]["evidence"][0]["incident_id"] == saved.json()["incident_id"]
        )
        assert not after["memory"]["escalation"]
