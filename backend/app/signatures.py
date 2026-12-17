"""Cause-signature matching and candidate tiers. No app imports beyond models
and text, so both the policy (service.py) and the Groq adapter can use it."""

from .models import Incident, Result
from .text import normalize_log_template


import re

# Words that never carry a cause. "no" and "not" are kept on purpose: "no backoff"
# means something different from "backoff".
STOPWORDS = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "by", "with", "and", "or",
             "is", "are", "was", "were", "be", "it", "its", "this", "that", "from", "as"}
_TOKEN = re.compile(r"[a-z0-9]+")


def _stem(word: str) -> str:
    """Tiny suffix stripper: leases/lease, retries/retry, expired/expire, connections/connection."""
    for suffix, repl in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)] + repl
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def _tokens(text: str) -> set[str]:
    """Key tokens of one line: timestamps and IDs removed (normalize_log_template),
    numbers dropped except 4xx/5xx status codes, everything stemmed."""
    out = set()
    for tok in _TOKEN.findall(normalize_log_template(text).lower().replace("_", " ")):
        if tok.isdigit() and not re.fullmatch(r"[45]\d\d", tok):
            continue
        out.add(_stem(tok))
    return out


def _key_tokens(pattern: str) -> set[str]:
    return {t for t in _tokens(pattern) if t not in {_stem(w) for w in STOPWORDS}}


def signature_hit(record: Incident, logs: str) -> str | None:
    """The first cause_signature pattern whose key tokens all appear in one log line."""
    lines = [_tokens(line) for line in logs.splitlines()]
    for pattern in record.cause_signature:
        keys = _key_tokens(pattern)
        if keys and any(keys <= line for line in lines):
            return pattern
    return None


# Candidate tiers. Groq may reorder only within a tier.
CONFIRMED, MEMORY, GENERIC = 0, 1, 2


def hypothesis_tiers(policy: Result, logs: str) -> dict[str, int]:
    """Tier per hypothesis: a memory cause confirmed by today's logs, a memory
    cause without confirmation, or a generic family cause."""
    tiers: dict[str, int] = {}
    for record in policy.evidence:
        tier = CONFIRMED if signature_hit(record, logs) else MEMORY
        tiers[record.root_cause] = min(tier, tiers.get(record.root_cause, GENERIC))
    return {h: tiers.get(h, GENERIC) for h in policy.hypotheses}


def tier_sort(order: list[str], tiers: dict[str, int]) -> list[str]:
    """Stable sort into tier order: keeps the model's order inside each tier."""
    return sorted(order, key=lambda h: tiers.get(h, GENERIC))
