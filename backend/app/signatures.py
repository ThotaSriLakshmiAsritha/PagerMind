"""Cause-signature matching and candidate tiers. No app imports beyond models
and text, so both the policy (service.py) and the Groq adapter can use it."""

from .models import Incident, Result
from .text import normalize_log_template


def _words(pattern: str) -> list[str]:
    return normalize_log_template(pattern).lower().replace("_", " ").split()


def signature_hit(record: Incident, logs: str) -> str | None:
    """The first cause_signature pattern whose words all appear in one log line."""
    lines = [normalize_log_template(l).lower().replace("_", " ") for l in logs.splitlines()]
    for pattern in record.cause_signature:
        words = _words(pattern)
        if words and any(all(w in line for w in words) for line in lines):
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
