"""One transparent decision policy. Only recall can supply historical outcomes."""

import asyncio
import os
import re
from collections import defaultdict
from datetime import UTC, date, datetime

from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .models import Alert, DiffIncident, Incident, MemoryDiff, Result, Verification
from .signatures import signature_hit
from .text import instruction_like_lines, normalize_log_template

# Hindsight semantic score (cosine on MiniLM embeddings of normalized text).
# Measured on local Hindsight 1.3.2 (2026-12-17): repeats 0.73-0.82,
# paraphrases 0.44-0.61, unrelated incidents <= 0.47.
SIM_STRONG = 0.70
SIM_WEAK = 0.50


def recall_floor() -> float:
    """Weak-match floor; PAGERMIND_RECALL_FLOOR overrides it (default SIM_WEAK)."""
    return float(os.environ.get("PAGERMIND_RECALL_FLOOR", SIM_WEAK))


# --- verifier mode ------------------------------------------------------------
# lexical (default): the cause-signature matcher decides confirmation.
# nli: backend/app/verifier.py decides it from confirming/disconfirming claims.


def verifier_mode() -> str:
    return os.environ.get("PAGERMIND_VERIFIER_MODE", "lexical").strip().lower()


_verifier = None


def get_verifier():
    """The NLI verifier, loaded once (model warm-up included). Fails closed if the
    model is missing: every verdict is then UNCONFIRMED."""
    global _verifier
    if _verifier is None:
        from .nli_model import load_or_none
        from .verifier import CONTRA_THRESHOLD, ENTAIL_THRESHOLD, NeuroSymbolicVerifier

        _verifier = NeuroSymbolicVerifier(
            load_or_none(),
            entail=float(os.environ.get("PAGERMIND_NLI_ENTAIL", ENTAIL_THRESHOLD)),
            contra=float(os.environ.get("PAGERMIND_NLI_CONTRA", CONTRA_THRESHOLD)),
        )
    return _verifier


def _nli_gate(alert: Alert, backing: list[Incident]) -> tuple[str | None, Verification | None]:
    """(confirming line or None, the verdict to show). REFUTED records never confirm."""
    from .verifier import Claim

    use_disconfirming = os.environ.get("PAGERMIND_NLI_DISCONFIRMING", "1") != "0"
    claims = [Claim(r.confirming_claim, r.disconfirming_claim if use_disconfirming else "") for r in backing]
    verdicts = get_verifier().verify_many(alert.logs, claims)
    pairs = list(zip(backing, verdicts))
    shown = (
        next((p for p in pairs if p[1].status == "CONFIRMED"), None)
        or next((p for p in pairs if p[1].status == "REFUTED"), None)
        or (pairs[0] if pairs else None)
    )
    if shown is None:
        return None, None
    r, v = shown
    out = Verification(status=v.status, incident_id=r.incident_id, line=v.line, entailment=round(v.entailment, 4),
                       contradiction=round(v.contradiction, 4), neutral=round(v.neutral, 4), reason=v.reason)
    return (v.line if v.status == "CONFIRMED" else None), out


async def compare(
    alert: Alert, memory: Memory, triage: GroqTriage, *, baseline_only=False
):
    if baseline_only:
        return await triage.rank(alert, diagnose(alert)), None, None

    async def recall():
        try:
            return await memory.recall(
                normalize_log_template(alert.alert + "\n" + alert.logs)
            ), None
        except MemoryErrorResponse as exc:
            return None, str(exc)

    baseline, (records, error) = await asyncio.gather(
        triage.rank(alert, diagnose(alert)), recall()
    )
    if records is None:
        return baseline, None, error
    with_memory = await triage.rank(alert, diagnose(alert, records))
    return baseline, with_memory, None


# --- text normalization ---------------------------------------------------

STOPWORDS = {
    "error", "warn", "info", "payment", "service", "http", "post",
    "missing", "unknown", "the", "and", "for", "with",
}


def terms(value: str) -> set[str]:
    text = normalize_log_template(value).lower()
    return set(re.findall(r"[a-z_][a-z0-9_]{2,}|\b[45]\d\d\b", text)) - STOPWORDS


# --- failure families -----------------------------------------------------
# Strong signals name a failure mode. Weak signals name a component and never
# classify on their own (so "webhook TLS handshake" is not a queue problem).

FAMILIES = {
    "db_pool": {
        "strong": {"db_pool", "acquire", "leases", "pool_exhausted", "exhausted"},
        "weak": {"pool", "connections", "settlement"},
        "causes": ["Database connection pool saturation", "Slow database queries"],
        "check": "Inspect pool usage and connection wait times.",
    },
    "rate_limit": {
        "strong": {"429", "quota", "throttled", "throttling"},
        "weak": {"retry", "gateway"},
        "causes": ["Provider rate limiting", "Unexpected traffic burst"],
        "check": "Compare request volume with the provider quota.",
    },
    "webhook_queue": {
        "strong": {"backlog", "partition", "lag"},
        # "stalled" alone also describes exports, jobs and renderers.
        "weak": {"webhook", "consumer", "queue", "stalled"},
        "causes": ["Queue processing delay", "Slow webhook destination"],
        "check": "Review queue depth and consumer lag by partition.",
    },
    "tls": {
        "strong": {"tls", "handshake", "cert_expired", "x509", "certificate", "truststore"},
        "weak": {"expired", "verify"},
        "causes": ["Expired or untrusted TLS certificate", "Partner endpoint certificate change"],
        "check": "Inspect certificate expiry dates and the truststore bundle.",
    },
}


def rank_families(words: set[str]) -> list[tuple[str, int]]:
    scored = []
    for name, sig in FAMILIES.items():
        strong, weak = len(words & sig["strong"]), len(words & sig["weak"])
        if strong:
            scored.append((name, 3 * strong + weak))
    return sorted(scored, key=lambda x: -x[1])


def alert_families(words: set[str]) -> list[str]:
    """Top family, plus the runner-up when it is close (a cascading alert)."""
    ranked = rank_families(words)
    if len(ranked) > 1 and ranked[1][1] * 2 > ranked[0][1]:
        return [ranked[0][0], ranked[1][0]]
    return [ranked[0][0]] if ranked else []


# --- evidence -------------------------------------------------------------


def cause_key(record: Incident) -> str:
    if record.cause_key:
        return record.cause_key
    return "_".join(sorted(terms(record.root_cause)))


def evidence_check(record: Incident) -> str:
    """Select a read-only check from the reviewed cause, never replay a fix."""
    cause = terms(record.root_cause)
    if {"idle", "connections"} <= cause:
        action = "Check which workers hold the oldest idle connections"
    elif {"gateway", "retries"} <= cause:
        action = "Compare retry counts per payment with the gateway limit"
    elif {"webhook", "partition"} <= cause:
        action = "Check whether lag is concentrated on one webhook partition"
    elif "tls" in cause or "certificate" in cause:
        action = "Check the certificate expiry in the partner truststore"
    else:
        action = "Compare the current trace with the reviewed resolution"
    return f"{action} ({record.incident_id})."


# --- cause signatures ------------------------------------------------------
# Similar symptoms are not the same cause. A recalled incident may answer with
# confidence only when the log pattern that confirmed its cause is present now.

_SYMPTOM_WORDS = set().union(*(f["strong"] for f in FAMILIES.values()))


def suggest_signature(root_cause: str, logs: str) -> list[str]:
    """A starting point for the reviewer: the root-cause words that co-occur in
    one log line, minus words that only name the symptom. Editable at approval."""
    cause = [w for w in re.findall(r"[a-z0-9_]{3,}", root_cause.lower()) if w in terms(root_cause)]
    best: list[str] = []
    for line in logs.splitlines():
        words = terms(line)
        shared = [w for w in dict.fromkeys(cause) if w in words and w not in _SYMPTOM_WORDS]
        if len(shared) > len(best):
            best = shared
    return [" ".join(best[:3])] if best else []


def suggest_claim(root_cause: str) -> str:
    """Prefill for the reviewer's confirming claim (NLI verifier mode)."""
    return f"Logs show {root_cause}"


def confirm_check(record: Incident) -> str:
    if record.cause_signature:
        quoted = " or ".join(f"'{p}'" for p in record.cause_signature[:2])
        return f"Confirm or rule out {record.incident_id}: look for {quoted} in the logs or a fresh trace."
    return f"Confirm or rule out {record.incident_id}: {record.incident_id} has no recorded cause signature, compare its trace by hand."


def matches(alert: Alert, words: set[str], families: list[str], record: Incident) -> bool:
    if normalize_log_template(record.alert + " " + record.logs).lower() == normalize_log_template(
        alert.alert + " " + alert.logs
    ).lower():
        return True
    rec_words = terms(record.alert + " " + record.logs)
    rec_families = alert_families(rec_words)
    same_family = bool(set(rec_families) & set(families))
    if record.similarity is not None:
        # A weak match counts only when no keyword family contradicts it.
        return record.similarity >= SIM_STRONG or (
            record.similarity >= recall_floor() and (same_family or not families)
        )
    # Offline fallback (no Hindsight score): shared failure signal and >=2 shared terms.
    common = rec_words & words
    return same_family and len(common) >= 2


def _weight(record: Incident) -> float:
    try:
        age = (datetime.now(UTC).date() - date.fromisoformat(record.date)).days
    except ValueError:
        age = 0
    return (2.0 if record.source == "review" else 1.0) * 0.5 ** (max(age, 0) / 30)


def diagnose(alert: Alert, records: list[Incident] | None = None) -> Result:
    words = terms(alert.alert + " " + alert.logs)
    families = alert_families(words)
    causes: list[str] = []
    for fam in families:
        causes += FAMILIES[fam]["causes"]
    steps = [FAMILIES[f]["check"] for f in families]
    if len(steps) < 2:
        steps.append("Check recent releases and traffic changes.")

    evidence = [r for r in records or [] if matches(alert, words, families, r)]
    superseded = {r.supersedes for r in evidence if r.supersedes}
    evidence = [r for r in evidence if r.incident_id not in superseded]
    evidence.sort(key=lambda r: (r.similarity or 0, r.source == "review", r.date), reverse=True)

    votes: dict[str, float] = defaultdict(float)
    label: dict[str, str] = {}
    for r in evidence:
        key = cause_key(r)
        votes[key] += _weight(r)
        label.setdefault(key, r.root_cause)
    ranked = sorted(votes.items(), key=lambda kv: -kv[1])
    conflict = len(ranked) > 1 and ranked[1][1] >= 0.5 * ranked[0][1]
    if evidence and len(families) > 1:
        # Cascading symptoms: past incidents must explain every family, and agree.
        covered = {f for r in evidence for f in alert_families(terms(r.alert + " " + r.logs))}
        conflict = conflict or len(ranked) > 1 or not set(families) <= covered

    # Cause-signature gate: the top cause must be confirmed by the current logs.
    confirmed_by = None
    verification = None
    unconfirmed = False
    if evidence and not conflict and ranked:
        backing = [r for r in evidence if cause_key(r) == ranked[0][0]]
        if verifier_mode() == "nli":
            confirmed_by, verification = _nli_gate(alert, backing)
        else:
            confirmed_by = next((hit for r in backing if (hit := signature_hit(r, alert.logs))), None)
        unconfirmed = confirmed_by is None

    warnings = []
    if evidence:
        causes = list(dict.fromkeys([label[k] for k, _ in ranked] + causes))[:3]
        if conflict:
            steps = [
                "Compare the conflicting reports with a fresh trace.",
                "Escalate to the service owner.",
            ]
        elif unconfirmed:
            top_record = next(r for r in evidence if cause_key(r) == ranked[0][0])
            first = confirm_check(top_record)
            if verification is not None and verification.status == "REFUTED":
                first = (f"Matches {verification.incident_id}'s symptom, but this line contradicts it: "
                         f"{verification.line}")
            elif verification is not None:
                claim = top_record.confirming_claim or "(no confirming claim recorded)"
                first = f"Confirm or rule out {top_record.incident_id}: look for a log line showing: {claim}"
            steps = [
                first,
                "Similar past incident not confirmed by the current logs. Escalate for human review.",
            ]
        else:
            steps = [evidence_check(evidence[0]), steps[0]]
        warnings = [
            f"{r.incident_id}: {r.failed_fix}" for r in evidence if r.failed_fix
        ]
    elif len(families) > 1:
        # Cascading symptoms with no precedent: offer the head start, still escalate.
        steps = [steps[0], "Escalate: symptoms span several failure families."]
    if not causes:
        steps = [
            "Request a fresh trace and service metrics.",
            "Escalate to the payment service owner.",
        ]
    escalate = (
        not causes
        or conflict
        or unconfirmed
        or (not evidence and len(families) > 1)
        or (records is not None and not evidence)
    )
    if escalate and causes and not conflict and not evidence and len(families) == 1:
        steps = [steps[0], "No matching precedent. Escalate for human review."]
    if unconfirmed and not conflict:
        tier = "unconfirmed"
    elif escalate:
        tier = "novel" if not evidence else "conflict"
    else:
        tier = (
            "verified_repeat"
            if evidence and (evidence[0].similarity or 1) >= SIM_STRONG
            else "similar_precedent" if evidence else "generic"
        )
    return Result(
        mode="baseline" if records is None else "hindsight",
        hypotheses=causes,
        next_steps=steps,
        escalation=escalate,
        uncertainty="High" if escalate or not evidence else "Moderate",
        confirmed_by=confirmed_by,
        verification=verification,
        instruction_lines=instruction_like_lines(alert.logs),
        evidence_tier=tier,
        families=families,
        failed_fix_warnings=list(dict.fromkeys(warnings)),
        evidence=evidence,
    )


def memory_diff(before: Result, after: Result) -> MemoryDiff:
    """Explain what a newly retained incident changed between two answers
    to the same alert. Pure function of the two results."""
    old_ids = {r.incident_id for r in before.evidence}
    new_ids = {r.incident_id for r in after.evidence}
    added = [r for r in after.evidence if r.incident_id not in old_ids]
    prev_top = next(iter(before.hypotheses), None)
    new_top = next(iter(after.hypotheses), None)
    changed = prev_top != new_top or before.escalation != after.escalation
    driver = next((r for r in added if r.root_cause == new_top), added[0] if added else None)
    if not added:
        explanation = "No new incident was recalled, so memory did not change the answer."
    elif not changed:
        explanation = f"{driver.incident_id} was recalled but agrees with the previous answer."
    else:
        sim = f" (similarity {driver.similarity:.2f})" if driver.similarity is not None else ""
        who = "an engineer-reviewed" if driver.source == "review" else "a seed"
        if after.escalation:
            explanation = f"{driver.incident_id}{sim}, {who} incident, was recalled, and the alert still escalates."
        else:
            explanation = (
                f"{driver.incident_id}{sim}, {who} incident, now explains the alert: "
                f"'{new_top}' replaces "
                + (f"'{prev_top}'" if prev_top else "no diagnosis")
                + (" and escalation is no longer needed." if before.escalation else ".")
            )
    return MemoryDiff(
        changed=changed,
        previous_top=prev_top,
        new_top=new_top,
        previous_escalation=before.escalation,
        new_escalation=after.escalation,
        previous_tier=before.evidence_tier,
        new_tier=after.evidence_tier,
        new_evidence=[
            DiffIncident(
                incident_id=r.incident_id,
                root_cause=r.root_cause,
                similarity=r.similarity,
                reviewed=r.source == "review",
                failed_fix=r.failed_fix,
            )
            for r in added
        ],
        dropped_evidence=sorted(old_ids - new_ids),
        explanation=explanation,
    )
