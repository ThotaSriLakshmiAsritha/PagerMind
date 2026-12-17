import json
from unittest.mock import AsyncMock

import httpx2
import pytest
from fastapi.testclient import TestClient

from backend.app import evaluation, main
from backend.app.groq_adapter import ENDPOINT, MODEL, GroqTriage
from backend.app.hindsight_adapter import MemoryErrorResponse
from backend.app.synthetic_data import ALERTS, SEEDS

client = TestClient(main.app)
alert = {key: ALERTS[0][key] for key in ("alert", "logs")}


@pytest.fixture
def rig(monkeypatch):
    memory = AsyncMock()
    memory.recall.return_value = SEEDS
    monkeypatch.setattr(main, "memory", memory)
    requests = []
    replies = []

    def handler(request):
        assert str(request.url) == ENDPOINT
        assert request.headers["Authorization"] == "Bearer synthetic-token"
        payload = json.loads(request.content)
        requests.append(payload)
        context = json.loads(payload["messages"][1]["content"])
        order = list(reversed(range(len(context["hypotheses"]))))
        decision = {
            "hypothesis_order": order,
            "check_ids": [2, 1],
            "log_signal": context["logs"][:7],
            "escalate": False,
        }
        reply = replies.pop(0) if replies else {}
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx2.Response(reply, text="synthetic-token")
        message = {"content": json.dumps(decision | reply)}
        if "message" in reply:
            message = reply["message"]
        return httpx2.Response(
            200,
            json={
                "model": MODEL,
                "choices": [{"finish_reason": "stop", "message": message}],
            },
        )

    def factory():
        return GroqTriage(transport=httpx2.MockTransport(handler))

    monkeypatch.setenv("GROQ_API_KEY", "synthetic-token")
    monkeypatch.setattr(main, "GroqTriage", factory)
    monkeypatch.setattr(evaluation, "GroqTriage", factory)
    return memory, requests, replies


def context(request):
    return json.loads(request["messages"][1]["content"])


def test_shared_schema_separate_context(rig):
    memory, requests, _ = rig
    data = client.post("/api/analyze", json=alert).json()
    first, second = requests
    assert first["model"] == second["model"] == "openai/gpt-oss-120b"
    assert first["messages"][0] == second["messages"][0]
    assert first["response_format"] == second["response_format"]
    assert first["response_format"]["json_schema"]["strict"]
    assert all("tools" not in req for req in requests)
    assert context(first)["evidence"] == []
    assert "INC-" not in json.dumps(first)
    assert context(first)["logs"] == context(second)["logs"] == alert["logs"]
    assert context(second)["evidence"] == data["memory"]["evidence"]
    assert {item["incident_id"] for item in context(second)["evidence"]} == {
        "INC-104",
        "INC-097",
    }
    memory.retain.assert_not_called()
    for result in (data["baseline"], data["memory"]):
        assert result["engine"] == "groq" and result["model"] == MODEL
        assert result["approval_required"] and result["log_signal"] == alert["logs"][:7]
        assert (
            result["next_steps"][0] == "Compare failed and successful request traces."
        )
    assert data["baseline"]["hypotheses"][0] == "Slow database queries"


def test_baseline_has_no_memory_calls(rig):
    memory, requests, replies = rig
    replies.append({"escalate": True})
    result = client.post("/api/analyze", json={**alert, "mode": "baseline"}).json()
    assert not memory.mock_calls and len(requests) == 1
    assert result["memory"] is None and result["baseline"]["escalation"]


@pytest.mark.parametrize(
    "bad",
    [
        401,
        429,
        500,
        httpx2.ReadTimeout("synthetic-token"),
        TimeoutError(),
        httpx2.ConnectError("synthetic-token"),
        {"message": {"content": "invalid"}},
        {"message": {"tool_calls": [{}], "content": "{}"}},
        {"hypothesis_order": [0, 0]},
        {"check_ids": [0, -1]},
        {"check_ids": ["1", 0]},
        {"log_signal": "invented signal"},
        {"approval_required": False},
        {"hypothesis_order": [0, 1, 5]},
    ],
)
def test_fail_closed(rig, bad):
    _, requests, replies = rig
    replies.append(bad)
    response = client.post("/api/analyze", json=dict(**alert, mode="baseline"))
    result = response.json()["baseline"]
    assert len(requests) == 1 and "synthetic-token" not in response.text
    assert result["engine"] == "fallback" and result["fallback_reason"]
    assert result["model"] is None and result["approval_required"]
    assert result["hypotheses"][0] == "Database connection pool saturation"


def test_rule_escalations_skip_generation(rig):
    memory, requests, _ = rig
    for logs in ["trace missing", "webhook lag with db_pool timeout"]:
        response = client.post(
            "/api/analyze", json={"alert": "Anomaly", "logs": logs}
        ).json()
        assert (
            response["memory"]["escalation"]
            and response["baseline"]["engine"] == "safety"
        )
    # Escalations never get a ranking call; novel ones may only get a guess call.
    from backend.app.groq_adapter import GUESS_PROMPT

    assert all(r["messages"][0]["content"] == GUESS_PROMPT for r in requests)
    requests.clear()
    memory.recall.return_value = []
    result = client.post("/api/analyze", json=alert).json()["memory"]
    assert result["engine"] == "safety" and result["escalation"]
    memory.recall.side_effect = MemoryErrorResponse("Offline")
    result = client.post("/api/analyze", json=alert).json()
    assert result["baseline"]["engine"] == "groq" and result["memory"] is None
    # Only guess calls so far; the identical baseline ranking comes from the cache.
    assert sum(r["messages"][0]["content"] != GUESS_PROMPT for r in requests) == 1


def test_failed_provider_pauses_evaluation(rig):
    _, requests, replies = rig
    replies.extend([503, 503])
    assert all(r["hindsight"]["engine"] != "groq" for r in client.get("/api/evaluation").json()["cases"])
    assert not requests  # UI evaluations are rules-only by default
    rows = client.get("/api/evaluation?groq=true").json()["cases"]
    assert len(requests) == 2
    assert rows[2]["hindsight"]["engine"] == "fallback"
    novel = next(r for r in rows if r["alert"] == "Payment anomaly")
    assert novel["no_memory"]["engine"] == "safety"


def test_evaluation_invokes_both_modes_without_answers(rig):
    _, requests, _ = rig
    assert all(r["hindsight"]["engine"] != "groq" for r in client.get("/api/evaluation").json()["cases"])
    assert not requests  # UI evaluations are rules-only by default
    rows = client.get("/api/evaluation?groq=true").json()["cases"]
    assert requests
    assert all("expected" not in context(req) for req in requests)
    # Rows memory answers with confidence (the gateway repeat) go to Groq.
    gateway = next(r for r in rows if r["alert"] == "Gateway requests throttled")
    assert gateway["hindsight"]["engine"] == gateway["no_memory"]["engine"] == "groq"


def test_missing_key_never_posts(rig, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    _, requests, _ = rig
    data = client.post("/api/analyze", json=alert).json()
    assert not requests
    for mode in ["baseline", "memory"]:
        assert data[mode]["engine"] == "fallback" and data[mode]["model"] is None
    assert data["memory"]["evidence"]


def test_eval_mode_waits_out_a_short_429_and_disk_cache_persists(monkeypatch, tmp_path):
    import asyncio as aio

    import httpx2

    from backend.app import groq_adapter

    replies = [httpx2.Response(429, headers={"retry-after": "0"}), httpx2.Response(200, json={"ok": 1})]
    transport = httpx2.MockTransport(lambda request: replies.pop(0))
    monkeypatch.setenv("GROQ_API_KEY", "test")
    triage = groq_adapter.GroqTriage(transport=transport, wait_on_rate_limit=5)
    assert aio.run(triage._post({})) == {"ok": 1} and (triage.calls, triage.rate_limited) == (1, 1)

    monkeypatch.setenv("PAGERMIND_GROQ_CACHE", str(tmp_path / "c.json"))
    groq_adapter._cache_put("k", {"v": 1})
    groq_adapter._CACHE.clear()
    assert groq_adapter._cache_get("k") == {"v": 1}
