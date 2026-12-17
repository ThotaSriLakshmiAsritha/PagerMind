import json
import re
from pathlib import Path
from unittest.mock import AsyncMock

import httpx2
from fastapi.testclient import TestClient

from backend import warm_demo
from backend.app import groq_adapter, main
from backend.app.groq_adapter import MODEL, GroqTriage
from backend.app.synthetic_data import REWORDINGS, SEEDS


def handler(request):
    body = json.loads(request.content)
    ctx = json.loads(body["messages"][1]["content"])
    if body["response_format"]["json_schema"]["name"] == "novel_guesses":
        content = {"guesses": []}
    else:
        content = {"hypothesis_order": list(range(len(ctx["hypotheses"]))), "check_ids": [0, 1],
                   "log_signal": ctx["logs"].splitlines()[0][:40].strip(), "escalate": False}
    return httpx2.Response(200, headers={"x-ratelimit-remaining-requests": "77"},
                           json={"model": MODEL, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]})


def test_first_run_spends_calls_second_run_spends_none(monkeypatch):
    memory = AsyncMock()
    memory.recall.return_value = SEEDS
    memory.bank = "pagermind-test"
    monkeypatch.setattr(main, "memory", memory)
    main.health_status.invalidate()
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-token")
    monkeypatch.setattr(main, "GroqTriage", lambda: GroqTriage(transport=httpx2.MockTransport(handler)))
    groq_adapter.STATS.update(replies=0, remaining_requests=None)
    client = TestClient(main.app)
    first = warm_demo.warm(client)
    second = warm_demo.warm(client)
    assert first["spent"] > 0 and second["spent"] == 0
    assert first["remaining_requests"] == 77 and first["key_set"]
    assert len(first["lines"]) == len(warm_demo.demo_inputs())
    print("warm_demo Groq calls on the first run (mocked):", first["spent"])


def test_rewordings_match_the_frontend():
    tsx = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "main.tsx").read_text()
    block = tsx[tsx.index("const REWORDINGS"):tsx.index("];", tsx.index("const REWORDINGS"))]
    labels = re.findall(r'label: "([^"]+)"', block)
    alerts = re.findall(r'alert: "([^"]+)"', block)
    logs = re.findall(r'logs: "([^"]+)"', block)
    assert [{"label": a, "alert": b, "logs": c} for a, b, c in zip(labels, alerts, logs)] == REWORDINGS
