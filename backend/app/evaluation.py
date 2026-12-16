from typing import NamedTuple

from .groq_adapter import GroqTriage
from .models import Alert
from .service import compare


class Case(NamedTuple):
    alert: str
    logs: str
    expected: str | None
    evidence_ids: tuple[str, ...]


POOL = "Settlement worker holds idle connections"
RETRY = "Unbounded gateway retries"
QUEUE = "Stalled webhook partition consumer"
CASES = [
    Case(
        "Checkout delayed",
        "db_pool full during settlement",
        POOL,
        ("INC-104", "INC-097"),
    ),
    Case(
        "Worker timeout",
        "acquire failed at settlement worker",
        POOL,
        ("INC-104", "INC-097"),
    ),
    Case("Gateway failures", "provider 429 and retry burst", RETRY, ("INC-088",)),
    Case(
        "Payment throttled",
        "gateway quota consumed by retry traffic",
        RETRY,
        ("INC-088",),
    ),
    Case("Queue backlog", "webhook consumer lag rising", QUEUE, ("INC-081",)),
    Case("Delivery timeout", "stalled partition for webhook", QUEUE, ("INC-081",)),
    Case("Payment anomaly", "trace missing", None, ()),
    Case("Mixed symptoms", "webhook lag with db_pool timeout", None, ()),
]


def measure(case, result):
    ids = [record.incident_id for record in result.evidence]
    top = next(iter(result.hypotheses), None)
    return {
        "top": top,
        "engine": result.engine,
        "model": result.model,
        "fallback_reason": result.fallback_reason,
        "evidence": ids,
        "escalated": result.escalation,
        "correct": top == case.expected if case.expected else None,
        "hit": bool(set(ids).intersection(case.evidence_ids))
        if case.evidence_ids
        else None,
        "routing": result.escalation == (case.expected is None),
    }


def metrics(rows):
    def ratio(key):
        values = [r[key] for r in rows if r[key] is not None]
        return {"passed": sum(values), "total": len(values)}

    return {key: ratio(key) for key in ("correct", "hit", "routing")}


async def evaluate(memory):
    triage = GroqTriage()
    rows = []
    error = None
    for case in CASES:
        alert = Alert(alert=case.alert, logs=case.logs)
        baseline, recalled, failure = await compare(
            alert, memory, triage, baseline_only=bool(error)
        )
        error = error or failure
        row = {
            "alert": case.alert,
            "expected": case.expected,
            "baseline": measure(case, baseline),
        }
        if recalled is not None:
            row["memory"] = measure(case, recalled)
        rows.append(row)
    if error:
        for row in rows:
            row.pop("memory", None)
    return {
        "simulated": True,
        "cases": rows,
        "error": error,
        "baseline": metrics([r["baseline"] for r in rows]),
        "memory": None if error else metrics([r["memory"] for r in rows]),
    }
