from fastapi.testclient import TestClient

from backend.app import main
from backend.app.models import Alert
from backend.app.service import diagnose, memory_diff
from backend.app.synthetic_data import SEEDS

client = TestClient(main.app)
alert = Alert(alert="Receipt export delayed", logs="receipt renderer waiting for font bundle export stalled")


def reviewed():
    return SEEDS[0].model_copy(update={
        "incident_id": "INC-NEW123", "alert": alert.alert, "logs": alert.logs,
        "root_cause": "Missing font bundle", "failed_fix": "Retrying the export did nothing.",
        "source": "review", "similarity": 0.91, "cause_signature": ["font bundle"],
    })


def test_diff_explains_new_reviewed_incident():
    before = diagnose(alert, [])
    after = diagnose(alert, [reviewed()])
    d = memory_diff(before, after)
    assert d.changed and before.escalation and not d.new_escalation
    assert d.previous_top is None and d.new_top == "Missing font bundle"
    (inc,) = d.new_evidence
    assert inc.incident_id == "INC-NEW123" and inc.reviewed and inc.similarity == 0.91
    assert inc.failed_fix and "INC-NEW123" in d.explanation and "0.91" in d.explanation


def test_diff_no_change_when_nothing_new():
    r = diagnose(alert, [reviewed()])
    d = memory_diff(r, r)
    assert not d.changed and d.new_evidence == [] and "did not change" in d.explanation


def test_diff_endpoint():
    before = diagnose(alert, [])
    after = diagnose(alert, [reviewed()])
    body = {"before": before.model_dump(), "after": after.model_dump()}
    data = client.post("/api/memory/diff", json=body).json()
    assert data["changed"] and data["new_evidence"][0]["incident_id"] == "INC-NEW123"
