"""Groq may reorder candidates only within a tier:
confirmed memory cause > unconfirmed memory cause > generic family cause."""

import json

from backend.app.eval_dataset import EVAL_SEEDS
from backend.app.groq_adapter import MODEL, validated_result
from backend.app.models import Alert
from backend.app.service import diagnose

RETRY = next(r for r in EVAL_SEEDS if r.incident_id == "INC-088")
POOL = next(r for r in EVAL_SEEDS if r.incident_id == "INC-104")


def reply(order, signal):
    content = {"hypothesis_order": order, "check_ids": [0, 1], "log_signal": signal, "escalate": False}
    return {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]}


def ranked(alert, records, order, signal):
    policy = diagnose(alert, records)
    # Rank as Groq would see it, even when the policy itself escalates.
    policy = policy.model_copy(update={"escalation": False})
    checks = [*policy.next_steps, "Compare failed and successful request traces."]
    return policy, validated_result(reply(order, signal), alert, policy, checks)


def test_order_inside_tiers_is_kept():
    alert = Alert(alert="Gateway throttled", logs="gateway retry burst attempt=6\nprovider HTTP 429 quota exceeded")
    policy, result = ranked(alert, [RETRY.model_copy(update={"similarity": 0.8})], [0, 2, 1], "provider HTTP 429 quota exceeded")
    assert policy.hypotheses[0] == RETRY.root_cause
    # Memory cause first (unchanged), generic causes swapped by the model.
    assert result.hypotheses == [policy.hypotheses[0], policy.hypotheses[2], policy.hypotheses[1]]
    assert not any("re-sorted" in w for w in result.warnings)


def test_generic_cause_above_memory_cause_is_re_sorted():
    alert = Alert(alert="Gateway throttled", logs="gateway retry burst attempt=6\nprovider HTTP 429 quota exceeded")
    policy, result = ranked(alert, [RETRY.model_copy(update={"similarity": 0.8})], [1, 0, 2], "provider HTTP 429 quota exceeded")
    assert result.hypotheses[0] == RETRY.root_cause
    assert result.hypotheses[1:] == [policy.hypotheses[1], policy.hypotheses[2]]
    assert any("re-sorted" in w for w in result.warnings)


def test_confirmed_memory_cause_stays_above_unconfirmed():
    from backend.app.signatures import CONFIRMED, MEMORY, hypothesis_tiers, tier_sort

    alert = Alert(alert="Checkout and gateway", logs="settlement worker holds idle connections, leases kept\nprovider HTTP 429")
    policy = diagnose(alert, [POOL.model_copy(update={"similarity": 0.8}), RETRY.model_copy(update={"similarity": 0.8})])
    tiers = hypothesis_tiers(policy, alert.logs)
    assert tiers[POOL.root_cause] == CONFIRMED and tiers[RETRY.root_cause] == MEMORY
    assert tier_sort([RETRY.root_cause, POOL.root_cause], tiers) == [POOL.root_cause, RETRY.root_cause]


def test_regression_held_out_spike_of_throttled_card_auths():
    """The captured held-out reply (eval/runs/heldout-groq-2026-12-17.json, cached
    hypothesis_order [1, 0, 2]) put the generic 'Provider rate limiting' above the
    remembered 'Unbounded gateway retries'. It must now be re-sorted."""
    held = json.load(open("eval/heldout.json"))["cases"]
    case = next(c for c in held if c["alert"] == "Spike of throttled card auths")
    alert = Alert(alert=case["alert"], logs=case["logs"])
    policy, result = ranked(alert, [RETRY.model_copy(update={"similarity": 0.6})], [1, 0, 2],
                            "ERROR provider says quota exhausted, request throttled")
    assert policy.hypotheses[:2] == ["Unbounded gateway retries", "Provider rate limiting"]
    assert result.hypotheses[0] == "Unbounded gateway retries"
