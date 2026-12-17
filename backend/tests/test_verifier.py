"""NeuroSymbolicVerifier with stubbed scores: the model is never loaded here."""

import json

import pytest

from backend.app.nli_model import label_indices
from backend.app.verifier import Claim, NeuroSymbolicVerifier, clean_line, zero_count_guard

CLAIM = "The settlement worker is holding idle database connections."


def stub(table):
    """table: substring of premise or hypothesis -> scores; default neutral."""

    def predict(pairs):
        out = []
        for premise, hyp in pairs:
            s = {"entailment": 0.05, "contradiction": 0.05, "neutral": 0.9}
            for key, val in table.items():
                if key in premise or key in hyp:
                    s = dict(zip(("entailment", "contradiction", "neutral"), val))
            out.append(s)
        return out

    return predict


def test_clean_line_strips_timestamp_and_level_only():
    assert clean_line("14:32:07 WARN  settlement worker holds 47") == "settlement worker holds 47"
    assert clean_line("2026-12-17T08:11:04Z WARN db-monitor kept 94") == "db-monitor kept 94"
    assert clean_line("[00:31:44] checkout-api WARN slow") == "checkout-api WARN slow"
    assert clean_line("plain line") == "plain line"


def test_confirmed_cites_original_line():
    logs = "14:32:06 ERROR pool full\n14:32:07 WARN settlement worker holds 47 idle connections"
    v = NeuroSymbolicVerifier(stub({"holds 47": (0.9, 0.02, 0.08)})).verify(logs, Claim(CLAIM))
    assert v.status == "CONFIRMED" and v.line == "14:32:07 WARN settlement worker holds 47 idle connections"
    assert v.entailment == 0.9 and v.reason == "entails_confirming_claim"


def test_confirming_line_with_ok_is_not_guarded():
    logs = "settlement worker holds 47 idle connections, health check ok"
    v = NeuroSymbolicVerifier(stub({"holds 47": (0.9, 0.02, 0.08)})).verify(logs, Claim(CLAIM))
    assert v.status == "CONFIRMED"


def test_refuted_by_disconfirming_claim_first():
    logs = "settlement daemon disabled\nsettlement worker holds 47 idle connections"
    claim = Claim(CLAIM, "The settlement worker is not running.")
    predict = stub({"holds 47": (0.9, 0.02, 0.08), "disabled": (0.1, 0.1, 0.8)})

    def p(pairs):
        out = predict(pairs)
        for i, (prem, hyp) in enumerate(pairs):
            if "disabled" in prem and "not running" in hyp:
                out[i] = {"entailment": 0.95, "contradiction": 0.01, "neutral": 0.04}
        return out

    v = NeuroSymbolicVerifier(p).verify(logs, claim)
    assert v.status == "REFUTED" and v.reason == "entails_disconfirming_claim" and v.line == "settlement daemon disabled"


def test_refuted_by_contradiction():
    logs = "settlement worker holds 47 idle connections\nsettlement worker released all connections"
    v = NeuroSymbolicVerifier(stub({"holds 47": (0.9, 0.02, 0.08), "released": (0.01, 0.8, 0.19)})).verify(logs, Claim(CLAIM))
    assert v.status == "REFUTED" and v.reason == "contradicts_confirming_claim" and "released" in v.line


def test_unconfirmed_below_thresholds():
    v = NeuroSymbolicVerifier(stub({})).verify("checkout p99 4.8s", Claim(CLAIM))
    assert v.status == "UNCONFIRMED" and v.reason == "below_thresholds"


def test_zero_count_guard_downgrades_confirmation_not_refutes():
    logs = "settlement-worker idle, 0 connections held"
    v = NeuroSymbolicVerifier(stub({"0 connections": (0.9, 0.02, 0.08)})).verify(logs, Claim(CLAIM))
    assert v.status == "UNCONFIRMED" and v.reason == "zero_count_guard" and v.line == logs


@pytest.mark.parametrize("line", [
    "settlement-worker idle, 0 connections held",
    "batch-reconciler 0 leases",
    "0 in-flight messages",
    "pool connections=0",
    "consumer lag=0",
    "connections held: 0",
    "settlement worker idle",
    "settlement-worker status=idle",
])
def test_guard_positive(line):
    assert zero_count_guard(line, CLAIM)


@pytest.mark.parametrize("line", [
    "settlement worker holds 47 idle connections",  # "idle" not next to the subject
    "settlement worker healthy and ok",
    "settlement worker normal",
    "no settlement connections",
    "not holding connections",
    "10 connections held",
    "lag=0.5s",
    "retries=0 on gateway",
])
def test_guard_negative(line):
    assert not zero_count_guard(line, CLAIM)


def test_error_fails_closed():
    def boom(pairs):
        raise RuntimeError("onnx exploded")

    v = NeuroSymbolicVerifier(boom).verify("settlement worker holds 47 idle connections", Claim(CLAIM))
    assert v.status == "UNCONFIRMED" and v.reason == "verifier_error_fail_closed"


def test_missing_model_fails_closed():
    v = NeuroSymbolicVerifier(None).verify("settlement worker holds 47", Claim(CLAIM))
    assert v.status == "UNCONFIRMED" and v.reason == "verifier_error_fail_closed"


def test_wrong_score_count_fails_closed():
    v = NeuroSymbolicVerifier(lambda pairs: []).verify("a line here", Claim(CLAIM))
    assert v.reason == "verifier_error_fail_closed"


def test_empty_claim_is_unconfirmed_without_model_call():
    calls = []
    v = NeuroSymbolicVerifier(lambda p: calls.append(p) or []).verify("a line", Claim(""))
    assert v.status == "UNCONFIRMED" and v.reason == "no_confirming_claim" and not calls


def test_all_candidates_in_one_batched_call():
    calls = []

    def p(pairs):
        calls.append(len(pairs))
        return [{"entailment": 0.1, "contradiction": 0.1, "neutral": 0.8} for _ in pairs]

    out = NeuroSymbolicVerifier(p).verify_many("l1 x\nl2 y\nl3 z", [Claim("A is b."), Claim("C is d.", "C is off."), Claim("")])
    assert calls == [9] and [v.status for v in out] == ["UNCONFIRMED"] * 3


def test_label_mapping_from_config():
    assert label_indices({"id2label": {"0": "contradiction", "1": "entailment", "2": "neutral"}}) == {
        "contradiction": 0, "entailment": 1, "neutral": 2}
    assert label_indices({"id2label": {"0": "ENTAILMENT", "1": "Neutral", "2": "CONTRADICTION"}})["contradiction"] == 2


@pytest.mark.parametrize("config", [{}, {"id2label": {}}, {"id2label": {"0": "LABEL_0", "1": "LABEL_1", "2": "LABEL_2"}},
                                    {"id2label": {"0": "entailment", "1": "entailment", "2": "neutral"}}])
def test_label_mapping_unresolvable_raises(config):
    with pytest.raises(ValueError):
        label_indices(config)


def test_pinned_model_config_resolves_if_cached():
    from backend.app.nli_model import model_dir

    path = model_dir() / "config.json"
    if not path.exists():
        pytest.skip("model not downloaded")
    assert set(label_indices(json.loads(path.read_text()))) == {"entailment", "contradiction", "neutral"}


def test_nli_doc_is_rendered_from_saved_runs():
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("render_nli", root / "eval" / "render_nli.py")
    rn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rn)
    assert (root / "docs" / "NLI_VERIFIER.md").read_text() == rn.render(), "run python3 eval/render_nli.py --write"
