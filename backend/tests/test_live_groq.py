"""Opt-in live Groq test (PAGERMIND_LIVE_TEST=1 and a key in .env). Two real
requests: one ranking, one novel-alert guess. conftest removes the key from
every other test, so this test restores it explicitly."""

import asyncio
import os

import pytest

from backend.app import main  # noqa: F401  loads .env
from backend.app.groq_adapter import MODEL, GroqTriage
from backend.app.models import Alert
from backend.app.service import diagnose
from backend.app.synthetic_data import SEEDS

KEY = os.getenv("GROQ_API_KEY", "").strip()
live = pytest.mark.skipif(
    os.getenv("PAGERMIND_LIVE_TEST") != "1" or not KEY, reason="live Groq opt-in"
)


@live
def test_live_groq_ranks_a_known_repeat(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.delenv("PAGERMIND_GROQ_CACHE", raising=False)
    alert = Alert(
        alert="Checkout latency spike",
        logs="14:32:06 ERROR db_pool acquire timeout active 50/50\n14:32:08 ERROR POST /checkout 503 worker=settlement",
    )
    result = asyncio.run(GroqTriage().rank(alert, diagnose(alert, SEEDS)))
    assert result.engine == "groq", result.fallback_reason
    assert result.model == MODEL
    assert result.log_signal and result.log_signal in alert.logs
    assert result.approval_required


@live
def test_live_groq_guesses_stay_labelled_and_escalated(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.delenv("PAGERMIND_GROQ_CACHE", raising=False)
    alert = Alert(
        alert="DNS resolution failing",
        logs="10:01:02 ERROR getaddrinfo ENOTFOUND fraud-api.internal from risk scorer\n"
        "10:01:03 WARN risk score defaulted to manual review",
    )
    result = asyncio.run(GroqTriage().rank(alert, diagnose(alert, [])))
    assert result.escalation
    # Either grounded guesses or an explicit rejection warning, never silence.
    assert result.unverified_hypotheses or result.warnings
    for guess in result.unverified_hypotheses:
        assert guess.log_line in alert.logs.splitlines()
