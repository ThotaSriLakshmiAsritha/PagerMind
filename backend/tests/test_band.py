"""Band bridge against BandMockRoom only. No live Band workspace is used."""

import httpx2
import pytest
from fastapi.testclient import TestClient

from backend.app import band_adapter, main
from backend.app.band_adapter import BandHttpRoom, BandMockRoom, parse_approval
from backend.app.synthetic_data import ALERTS
from backend.tests.test_workflow import provider  # noqa: F401  reuse the fake memory

client = TestClient(main.app)
SECRET = {"X-PagerMind-Secret": "s3cret"}


@pytest.fixture
def band(monkeypatch, provider):  # noqa: F811
    monkeypatch.setenv("BAND_ENABLED", "true")
    monkeypatch.setenv("BAND_WEBHOOK_SECRET", "s3cret")
    room = BandMockRoom()
    monkeypatch.setattr(main, "band_room", room)
    main.band_pending.clear()
    return room, provider


def triage():
    body = {"chat_id": "room-1", "handle": "oncall", **{k: ALERTS[0][k] for k in ("alert", "logs")}}
    return client.post("/api/band/triage", json=body).json()


def inbound(content, sender_type="User", chat="room-1", headers=SECRET):
    body = {"chat_id": chat, "message": {"content": content, "sender_type": sender_type}}
    return client.post("/api/band/inbound", json=body, headers=headers)


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BAND_ENABLED", raising=False)
    body = {"chat_id": "r", "handle": "h", "alert": "Checkout slow", "logs": "db_pool timeout"}
    assert client.post("/api/band/triage", json=body).status_code == 404
    # The inbound webhook is closed too, even with a valid-looking secret.
    assert inbound("approve PM-AAAAAA fix: x").status_code == 404


def test_app_runs_with_no_band_env_at_all(monkeypatch):
    for var in ("BAND_ENABLED", "BAND_AGENT_API_KEY", "BAND_API_URL", "BAND_WEBHOOK_SECRET"):
        monkeypatch.delenv(var, raising=False)
    from fastapi.testclient import TestClient as TC

    with TC(main.app) as fresh:
        assert fresh.get("/api/alerts").status_code == 200
        assert fresh.post("/api/band/inbound", json={"chat_id": "r", "message": {"content": "x", "sender_type": "User"}}).status_code == 404


def test_triage_posts_both_sides_with_mention(band):
    room, _ = band
    data = triage()
    (msg,) = room.sent
    assert msg["content"].startswith("@oncall") and data["token"] in msg["content"]
    assert "Baseline:" in msg["content"] and "With Hindsight:" in msg["content"]
    assert "Do not repeat" in msg["content"] and "INC-" in msg["content"]


def test_human_approval_retains_through_normal_path(band):
    room, memory = band
    token = triage()["token"]
    r = inbound(f"approve {token} fix: Released idle settlement leases. failed: Cache flush did nothing.")
    assert r.json()["retained"] and r.json()["incident_id"].startswith("INC-")
    record = memory.retain.call_args.args[0]
    assert record.source == "review" and record.root_cause == "Settlement worker holds idle connections"
    assert record.failed_fix == "Cache flush did nothing."
    assert "Saved INC-" in room.sent[-1]["content"]
    assert inbound(f"approve {token} fix: again").json()["ignored"]  # token is single-use


def test_agents_wrong_rooms_and_bad_secrets_cannot_approve(band):
    _, memory = band
    token = triage()["token"]
    assert inbound(f"approve {token} fix: x" * 2, sender_type="Agent").json()["ignored"]
    assert inbound(f"approve {token} fix: done fixing", chat="room-2").json()["ignored"]
    assert inbound(f"approve {token} fix: done fixing", headers={}).status_code == 401
    assert inbound(f"approve {token} fix: done", headers={"X-PagerMind-Secret": "nope"}).status_code == 401
    memory.retain.assert_not_called()


def test_missing_fix_asks_again(band):
    room, memory = band
    token = triage()["token"]
    assert inbound(f"approve {token}").json()["retained"] is False
    assert "fix:" in room.sent[-1]["content"]
    memory.retain.assert_not_called()


def test_parse_approval():
    p = parse_approval("ok approve pm-ab12cd cause: Disk full fix: Cleared exports failed: restart")
    assert p == {"token": "PM-AB12CD", "root_cause": "Disk full", "resolution": "Cleared exports", "failed_fix": "restart"}
    assert parse_approval("looks good") is None


def test_mock_matches_band_mention_rules():
    import asyncio

    with pytest.raises(ValueError):
        asyncio.run(BandMockRoom().send_message("c", "no mention", []))


def test_http_room_uses_documented_endpoint(monkeypatch):
    import asyncio

    seen = {}

    def handler(request):
        seen.update(url=str(request.url), key=request.headers["X-API-Key"], body=request.content)
        return httpx2.Response(201, json={"data": {"id": "m1", "recipients": [], "success": True}})

    monkeypatch.setenv("BAND_AGENT_API_KEY", "band_a_test")
    room = BandHttpRoom(transport=httpx2.MockTransport(handler))
    assert asyncio.run(room.send_message("c1", "@oncall hi", [{"handle": "oncall"}])) == "m1"
    assert seen["url"] == "https://api.band.ai/api/v1/agent/chats/c1/messages"
    assert seen["key"] == "band_a_test" and b'"mentions"' in seen["body"]
    monkeypatch.delenv("BAND_AGENT_API_KEY")
    with pytest.raises(RuntimeError):
        BandHttpRoom()
