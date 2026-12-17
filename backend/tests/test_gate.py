"""The similarity gate: thresholds, family veto, offline fallback, normalization."""

import pytest

from backend.app.models import Alert, Incident
from backend.app.service import SIM_STRONG, SIM_WEAK, alert_families, diagnose, terms
from backend.app.synthetic_data import SEEDS
from backend.app.text import normalize_log_template

POOL_SEED = SEEDS[0]
QUEUE_SEED = SEEDS[3]


def scored(record: Incident, sim):
    return record.model_copy(update={"similarity": sim})


def mem(alert, logs, records):
    return diagnose(Alert(alert=alert, logs=logs), records)


@pytest.mark.parametrize(
    "sim, expect",
    [(SIM_STRONG, True), (SIM_STRONG - 0.01, True), (SIM_WEAK, True), (SIM_WEAK - 0.01, False)],
)
def test_same_family_thresholds(sim, expect):
    # Same failure family: a weak score is enough, below weak is not.
    r = mem("Checkout slow", "db_pool acquire timeout", [scored(POOL_SEED, sim)])
    assert bool(r.evidence) is expect


@pytest.mark.parametrize("sim, expect", [(0.69, False), (0.70, True), (0.9, True)])
def test_contradicting_family_needs_strong_score(sim, expect):
    # A TLS alert must not borrow a queue incident unless similarity is strong.
    r = mem("Webhook TLS handshake failed", "tls verify failed", [scored(QUEUE_SEED, sim)])
    assert bool(r.evidence) is expect


def test_no_family_alert_accepts_weak_score():
    r = mem("Checkout hanging", "requests waiting on postgres connections held by settlement jobs", [scored(POOL_SEED, 0.55)])
    assert r.evidence and not r.escalation


def test_offline_rule_without_score():
    hit = mem("Checkout slow", "db_pool acquire timeout settlement", [POOL_SEED])
    miss = mem("Checkout slow", "trace missing entirely", [POOL_SEED])
    assert hit.evidence and not miss.evidence and miss.escalation


def test_normalization_strips_volatile_tokens():
    a = normalize_log_template("14:32:06 ERROR req-9f8e7d6c pool 10.0.0.12:5432 2026-12-17T01:02:03Z")
    b = normalize_log_template("09:01:59 ERROR req-0a1b2c3d pool 10.0.4.7:5432 2025-01-01T00:00:00Z")
    assert a == b


def test_status_codes_are_terms():
    assert {"502", "429"} <= terms("upstream 502 then 429")


def test_component_noun_alone_never_classifies():
    assert alert_families(terms("webhook consumer")) == []
    assert alert_families(terms("webhook tls handshake")) == ["tls"]


def test_adapter_reads_semantic_cosine_and_keeps_best_chunk(monkeypatch):
    import asyncio
    from types import SimpleNamespace as NS

    from backend.app.hindsight_adapter import Memory

    meta = {"incident": POOL_SEED.model_dump_json()}

    def fact(sem, final):
        return NS(document_id=POOL_SEED.incident_id, metadata=meta,
                  scores=NS(semantic=sem, final=final, reranker=None, keyword=None))

    class Client:
        async def arecall(self, **_):
            # The fused `final` score must be ignored; only the cosine counts.
            return NS(results=[fact(0.61, 0.99), fact(0.74, 0.01), fact(None, 0.5)])

    m = Memory("unit")
    monkeypatch.setattr(m, "_shared_client", lambda: Client())
    records = asyncio.run(m.recall("q"))
    assert len(records) == 1 and records[0].similarity == 0.74


def test_stalled_export_is_not_a_queue_problem():
    assert alert_families(terms("receipt renderer waiting for font bundle export stalled")) == []
