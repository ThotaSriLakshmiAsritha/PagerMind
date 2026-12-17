import pytest

from backend.app.eval_dataset import EVAL_SEEDS
from backend.app.signatures import signature_hit

POOL = next(r for r in EVAL_SEEDS if r.incident_id == "INC-104")


def rec(*patterns):
    return POOL.model_copy(update={"cause_signature": list(patterns)})


@pytest.mark.parametrize("line, pattern", [
    ("2026-12-20T03:11:42Z WARN Settlement worker kept 40 LEASES", "settlement lease"),  # timestamp, case, plural
    ("req-7c1a9e22 settlement holding the connections", "settlement connection"),         # request ID ignored
    ("the gateway retried 14 times with no backoff", "no backoff"),                        # "no" is kept
    ("upstream returned 503 for every retry", "503 retry"),                                # 5xx code kept
    ("partner certificate in the truststore has expired", "truststore certificate expired"),
    ("pool size 50 of 50 settlement", "settlement 50"),  # plain numbers are ignored on both sides
])
def test_matches(line, pattern):
    assert signature_hit(rec(pattern), "db_pool acquire timeout\n" + line) == pattern


@pytest.mark.parametrize("logs, pattern", [
    ("settlement window opened\nleases look fine", "settlement lease"),          # words in different lines
    ("retry policy with exponential backoff", "no backoff"),                     # missing "no"
    ("upstream returned 504", "503 retry"),                                      # different status code
])
def test_does_not_match(logs, pattern):
    assert signature_hit(rec(pattern), logs) is None


def test_stopwords_and_ids_in_the_pattern_are_ignored():
    assert signature_hit(rec("the settlement of the lease"), "settlement worker leases idle") == "the settlement of the lease"
    assert signature_hit(rec("the of and"), "anything at all") is None  # nothing left to match


def test_any_one_of_several_signatures_confirms():
    from backend.app.models import Incident
    from backend.app.signatures import signature_hit

    r = Incident(incident_id="INC-T01", alert="Pool full", logs="db_pool full", root_cause="Settlement holds connections",
                 resolution="Released leases.", source="seed", date="2026-12-01", cause_signature=["settlement lease", "settlement holds connections"])
    assert signature_hit(r, "settlement worker holds 40 connections") == "settlement holds connections"
    assert signature_hit(r, "db_pool full, worker=settlement") is None


def test_every_seed_has_at_least_two_signatures():
    from backend.app.eval_dataset import EVAL_SEEDS

    assert all(len(r.cause_signature) >= 2 for r in EVAL_SEEDS)
