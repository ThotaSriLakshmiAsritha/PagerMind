"""One transparent decision policy. Only recall can supply historical outcomes."""

import re
from collections import Counter

from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .models import Alert, Incident, Result


async def compare(
    alert: Alert, memory: Memory, triage: GroqTriage, *, baseline_only=False
):
    baseline = await triage.rank(alert, diagnose(alert))
    if baseline_only:
        return baseline, None, None
    try:
        records = await memory.recall(alert.alert + "\n" + alert.logs)
    except MemoryErrorResponse as exc:
        return baseline, None, str(exc)
    policy = diagnose(alert, records)
    with_memory = await triage.rank(alert, policy)
    if (
        getattr(memory, "supports_reflect", False) is True
        and hasattr(memory, "reflect")
        and with_memory.evidence
        and not with_memory.escalation
    ):
        reflect_text = await memory.reflect(
            f"Given alert '{alert.alert}' with logs '{alert.logs}', summarize the most likely root cause, "
            "relevant past incident IDs, and failed fixes to avoid."
        )
        if isinstance(reflect_text, str) and reflect_text.strip():
            with_memory = with_memory.model_copy(
                update={"reflect_summary": reflect_text.strip()}
            )
    return baseline, with_memory, None


# Diagnostic signals, generic differential, and a read-only check for each family.
FAMILIES = [
    (
        {"pool", "db_pool", "acquire", "connections", "leases"},
        ["Database connection pool saturation", "Slow database queries"],
        "Inspect pool usage and connection wait times.",
    ),
    (
        {"429", "quota", "throttled", "throttling"},
        ["Provider rate limiting", "Unexpected traffic burst"],
        "Compare request volume with the provider quota.",
    ),
    (
        {"webhook", "consumer", "partition", "backlog"},
        ["Queue processing delay", "Slow webhook destination"],
        "Review queue depth and consumer lag by partition.",
    ),
]


def evidence_check(record: Incident) -> str:
    """Select a read-only check from the reviewed cause, never replay a fix."""
    cause = terms(record.root_cause)
    if {"idle", "connections"} <= cause:
        action = "Check which workers hold the oldest idle connections"
    elif {"gateway", "retries"} <= cause:
        action = "Compare retry counts per payment with the gateway limit"
    elif {"webhook", "partition"} <= cause:
        action = "Check whether lag is concentrated on one webhook partition"
    else:
        action = "Compare the current trace with the reviewed resolution"
    return f"{action} ({record.incident_id})."


def terms(value):
    return set(re.findall(r"[a-z_]{3,}|429|503", value.lower())) - {
        "error",
        "warn",
        "info",
        "payment",
        "service",
        "http",
        "post",
        "missing",
        "unknown",
    }


def diagnose(alert: Alert, records: list[Incident] | None = None) -> Result:
    words = terms(alert.alert + " " + alert.logs)
    families = [
        (signals, causes, step) for signals, causes, step in FAMILIES if signals & words
    ]
    causes, steps, evidence = [], [], []
    if len(families) == 1:
        signals, generic, check = families[0]
        causes = list(generic)
        steps = [check, "Check recent releases and traffic changes."]
        for record in records or []:
            common = terms(record.alert + " " + record.logs) & words
            if signals & common and len(common) >= 2:
                evidence.append(record)
    elif not families and len(terms(alert.logs)) >= 3:
        # A reviewed recurrence outside the three known families requires an exact match.
        evidence = [
            r
            for r in records or []
            if r.source == "review" and (r.alert, r.logs) == (alert.alert, alert.logs)
        ]
    evidence.sort(key=lambda r: (r.source == "review", r.date), reverse=True)
    votes = Counter(r.root_cause for r in evidence)
    conflict = len(votes) > 1
    if evidence:
        causes = list(dict.fromkeys([k for k, _ in votes.most_common()] + causes))[:3]
        if conflict:
            steps = [
                "Compare the conflicting reports with a fresh trace.",
                "Escalate to the service owner.",
            ]
        else:
            steps = [
                evidence_check(evidence[0]),
                steps[0] if steps else "Verify the symptoms with a second engineer.",
            ]
    if not causes:
        steps = [
            "Request a fresh trace and service metrics.",
            "Escalate to the payment service owner.",
        ]
    escalate = not causes or conflict or (records is not None and not evidence)
    if escalate and causes and not conflict:
        steps = [steps[0], "No matching precedent. Escalate for human review."]
    return Result(
        mode="baseline" if records is None else "hindsight",
        hypotheses=causes,
        next_steps=steps,
        escalation=escalate,
        uncertainty="High" if escalate or not evidence else "Moderate",
        evidence=evidence,
    )
