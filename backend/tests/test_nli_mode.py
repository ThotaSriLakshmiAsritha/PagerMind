"""NLI verifier mode wired into diagnose() and app startup, with a stubbed predict."""

import logging

import pytest

from backend.app import service
from backend.app.models import Alert
from backend.app.synthetic_data import SEEDS
from backend.app.verifier import NeuroSymbolicVerifier


@pytest.fixture
def nli(monkeypatch):
    monkeypatch.setenv("PAGERMIND_VERIFIER_MODE", "nli")

    def use(predict):
        monkeypatch.setattr(service, "_verifier", NeuroSymbolicVerifier(predict, entail=0.65, contra=0.5))

    yield use


def seed(i, sim=0.8):
    return SEEDS[i].model_copy(update={"similarity": sim})


def scores(e, c, n=None):
    return {"entailment": e, "contradiction": c, "neutral": n if n is not None else 1 - e - c}


ALERT = Alert(alert="Checkout latency spike", logs="14:32:06 ERROR db_pool acquire timeout active 50/50\n14:32:07 WARN settlement worker holds 47 idle connections")


def test_confirmed_line_and_score_on_result(nli):
    nli(lambda pairs: [scores(0.9, 0.01) if "holds 47" in p else scores(0.05, 0.05) for p, _ in pairs])
    r = service.diagnose(ALERT, [seed(0), seed(1)])
    assert not r.escalation and r.verification.status == "CONFIRMED"
    assert r.confirmed_by == "14:32:07 WARN settlement worker holds 47 idle connections"
    assert r.verification.entailment == 0.9


def test_refuted_escalates_and_cites_line(nli):
    nli(lambda pairs: [scores(0.0, 0.9) if "holds 47" in p else scores(0.05, 0.05) for p, _ in pairs])
    r = service.diagnose(ALERT, [seed(0)])
    assert r.escalation and r.evidence_tier == "unconfirmed" and r.verification.status == "REFUTED"
    assert r.next_steps[0].startswith("Matches INC-104's symptom, but this line contradicts it: 14:32:07 WARN settlement")


def test_unconfirmed_and_empty_claim(nli):
    nli(lambda pairs: [scores(0.1, 0.1) for _ in pairs])
    r = service.diagnose(ALERT, [seed(0)])
    assert r.escalation and r.verification.status == "UNCONFIRMED" and r.confirmed_by is None
    nli(lambda pairs: [scores(0.99, 0.0) for _ in pairs])
    blank = seed(0).model_copy(update={"confirming_claim": ""})
    r = service.diagnose(ALERT, [blank])
    assert r.escalation and r.verification.reason == "no_confirming_claim"


def test_disconfirming_toggle(nli, monkeypatch):
    retry = seed(2)
    alert = Alert(alert="Gateway requests throttled", logs="provider HTTP 429\nretries capped at 3 with backoff")

    def p(pairs):
        return [scores(0.9, 0.0) if ("capped" in prem and "limited" in hyp) or ("429" in prem and "without" in hyp)
                else scores(0.05, 0.05) for prem, hyp in pairs]

    nli(p)
    assert service.diagnose(alert, [retry]).verification.reason == "entails_disconfirming_claim"
    monkeypatch.setenv("PAGERMIND_NLI_DISCONFIRMING", "0")
    assert service.diagnose(alert, [retry]).verification.status == "CONFIRMED"


def test_lexical_mode_has_no_verification(monkeypatch):
    monkeypatch.delenv("PAGERMIND_VERIFIER_MODE", raising=False)
    r = service.diagnose(ALERT, [seed(0)])
    assert r.verification is None and r.confirmed_by is not None


def test_recall_floor_env(monkeypatch):
    weak = seed(0, sim=0.40)
    assert not service.diagnose(ALERT, [weak]).evidence
    monkeypatch.setenv("PAGERMIND_RECALL_FLOOR", "0.38")
    assert service.diagnose(ALERT, [weak]).evidence


def test_missing_model_fails_closed_and_app_starts(monkeypatch, tmp_path, caplog):
    from fastapi.testclient import TestClient

    from backend.app import main

    monkeypatch.setenv("PAGERMIND_VERIFIER_MODE", "nli")
    monkeypatch.setenv("PAGERMIND_NLI_DIR", str(tmp_path))
    monkeypatch.setattr(service, "_verifier", None)
    with caplog.at_level(logging.WARNING), TestClient(main.app) as client:
        assert client.get("/api/alerts").status_code == 200
    assert service._verifier is not None and service._verifier.predict is None
    assert any("NLI verifier model unavailable" in r.message for r in caplog.records)
    r = service.diagnose(ALERT, [seed(0)])
    assert r.escalation and r.verification.reason == "verifier_error_fail_closed"
    monkeypatch.setattr(service, "_verifier", None)
