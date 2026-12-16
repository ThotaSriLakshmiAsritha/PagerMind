from datetime import UTC, datetime
from typing import NamedTuple

from .groq_adapter import GroqTriage
from .models import (
    Alert,
    Incident,
    LearningCurveReport,
    LearningCurveStep,
)
from .service import compare, diagnose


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


class CurveScenario(NamedTuple):
    alert: str
    logs: str
    family: str
    expected_cause: str
    resolution: str
    failed_fix: str | None = None


RECEIPT_CAUSE = "Missing font bundle in the receipt renderer"
TLS_CAUSE = "Expired webhook partner TLS bundle"

LEARNING_CURVE_CASES: list[CurveScenario] = [
    CurveScenario(
        "Checkout latency spike",
        "db_pool acquire timeout active 50/50 worker=settlement",
        "db_pool",
        POOL,
        "Released idle settlement leases and reset the pool.",
        "Flushing the checkout cache had no effect.",
    ),
    CurveScenario(
        "Gateway requests throttled",
        "gateway retry burst HTTP 429 provider quota exceeded",
        "gateway_429",
        RETRY,
        "Restored the retry limit and backoff policy.",
        "Raising gateway client timeout increased 429 bursts.",
    ),
    CurveScenario(
        "Webhook delivery delayed",
        "webhook queue lag 180s consumer stalled partition=3",
        "webhook_lag",
        QUEUE,
        "Restored the consumer assignment for the blocked partition.",
    ),
    CurveScenario(
        "Receipt export delayed",
        "receipt renderer waiting for font bundle export stalled",
        "receipt_renderer",
        RECEIPT_CAUSE,
        "Restored the missing font bundle and verified delivery.",
        "Retrying the export left the renderer waiting.",
    ),
    CurveScenario(
        "Checkout DB pool exhausted",
        "db_pool acquire timeout active 50/50 settlement worker",
        "db_pool",
        POOL,
        "Released idle settlement leases and reset the pool.",
        "Flushing the checkout cache had no effect.",
    ),
    CurveScenario(
        "Gateway quota exceeded",
        "gateway retry burst HTTP 429 provider quota",
        "gateway_429",
        RETRY,
        "Restored the retry limit and backoff policy.",
    ),
    CurveScenario(
        "Receipt export delayed",
        "receipt renderer waiting for font bundle export stalled",
        "receipt_renderer",
        RECEIPT_CAUSE,
        "Restored the missing font bundle and verified delivery.",
        "Retrying the export left the renderer waiting.",
    ),
    CurveScenario(
        "Webhook backlog",
        "webhook queue lag consumer stalled partition",
        "webhook_lag",
        QUEUE,
        "Restored the consumer assignment for the blocked partition.",
    ),
    CurveScenario(
        "Webhook TLS handshake failed",
        "tls verify failed partner webhook truststore expired",
        "tls_cert",
        TLS_CAUSE,
        "Rotated the partner TLS CA bundle in the webhook truststore.",
        "Restarting webhook pods did not renew the truststore.",
    ),
    CurveScenario(
        "Worker timeout",
        "acquire failed at settlement worker db_pool active 48/48",
        "db_pool",
        POOL,
        "Fixed the lease cleanup path in the settlement worker.",
        "Adding checkout replicas increased pool contention.",
    ),
    CurveScenario(
        "Payment throttled",
        "gateway quota consumed by retry traffic HTTP 429",
        "gateway_429",
        RETRY,
        "Restored the retry limit and backoff policy.",
    ),
    CurveScenario(
        "Delivery timeout",
        "stalled partition for webhook consumer lag rising",
        "webhook_lag",
        QUEUE,
        "Restored the consumer assignment for the blocked partition.",
    ),
    CurveScenario(
        "Webhook TLS handshake failed",
        "tls verify failed partner webhook truststore expired",
        "tls_cert",
        TLS_CAUSE,
        "Rotated the partner TLS CA bundle in the webhook truststore.",
        "Restarting webhook pods did not renew the truststore.",
    ),
    CurveScenario(
        "Checkout latency during settlement",
        "settlement worker db_pool acquire timeout active 48/48",
        "db_pool",
        POOL,
        "Released idle settlement leases and reset the pool.",
    ),
    CurveScenario(
        "Receipt export delayed",
        "receipt renderer waiting for font bundle export stalled",
        "receipt_renderer",
        RECEIPT_CAUSE,
        "Restored the missing font bundle and verified delivery.",
    ),
    CurveScenario(
        "Gateway failures",
        "provider 429 and gateway retry burst",
        "gateway_429",
        RETRY,
        "Restored the retry limit and backoff policy.",
    ),
    CurveScenario(
        "Queue backlog",
        "webhook consumer lag rising partition stalled",
        "webhook_lag",
        QUEUE,
        "Restored the consumer assignment for the blocked partition.",
    ),
    CurveScenario(
        "Webhook TLS handshake failed",
        "tls verify failed partner webhook truststore expired",
        "tls_cert",
        TLS_CAUSE,
        "Rotated the partner TLS CA bundle in the webhook truststore.",
    ),
    CurveScenario(
        "Checkout delayed",
        "db_pool full during settlement worker leases",
        "db_pool",
        POOL,
        "Released idle settlement leases and reset the pool.",
    ),
    CurveScenario(
        "Payment throttled",
        "gateway quota exceeded retry burst HTTP 429",
        "gateway_429",
        RETRY,
        "Restored the retry limit and backoff policy.",
    ),
]


def evaluate_learning_curve() -> LearningCurveReport:
    """Simulate 20 sequential incidents starting from an empty bank to measure MTTR & accuracy learning."""
    bank: list[Incident] = []
    steps: list[LearningCurveStep] = []
    base_hits = 0
    mem_hits = 0
    today = datetime.now(UTC).date().isoformat()

    for idx, scenario in enumerate(LEARNING_CURVE_CASES, start=1):
        alert = Alert(alert=scenario.alert, logs=scenario.logs)
        base_res = diagnose(alert, None)
        mem_res = diagnose(alert, list(bank))

        base_top = next(iter(base_res.hypotheses), None)
        mem_top = next(iter(mem_res.hypotheses), None)
        base_correct = base_top == scenario.expected_cause
        mem_correct = mem_top == scenario.expected_cause and not mem_res.escalation
        avoided_failed = any(r.failed_fix for r in mem_res.evidence)

        if base_correct:
            base_hits += 1
        if mem_correct:
            mem_hits += 1

        # Simulated MTTR model: escalation ~32m, generic family differential ~24m,
        # exact memory-backed match ~10m (or ~8m when a documented failed_fix saves a dead end).
        baseline_mttr = 32.0 if base_res.escalation else 24.0
        if mem_correct:
            memory_mttr = 8.0 if avoided_failed else 10.5
        elif mem_res.escalation:
            memory_mttr = 32.0
        else:
            memory_mttr = 24.0

        observations = len({r.root_cause for r in bank})
        steps.append(
            LearningCurveStep(
                step=idx,
                alert=scenario.alert,
                family=scenario.family,
                recalled_count=len(mem_res.evidence),
                baseline_correct=base_correct,
                memory_correct=mem_correct,
                baseline_mttr=baseline_mttr,
                memory_mttr=memory_mttr,
                avoided_failed_fix=avoided_failed,
                baseline_accuracy=round((base_hits / idx) * 100, 1),
                memory_accuracy=round((mem_hits / idx) * 100, 1),
                mental_model_observations=observations,
            )
        )

        # Retain resolved outcome into the progressive bank for subsequent incidents
        bank.append(
            Incident(
                incident_id=f"INC-SIM{idx:03d}",
                alert=scenario.alert,
                logs=scenario.logs,
                root_cause=scenario.expected_cause,
                resolution=scenario.resolution,
                failed_fix=scenario.failed_fix,
                source="review",
                date=today,
            )
        )

    total = len(steps)
    base_avg = round(sum(s.baseline_mttr for s in steps) / total, 1)
    mem_avg = round(sum(s.memory_mttr for s in steps) / total, 1)
    reduction = round(((base_avg - mem_avg) / base_avg) * 100, 1) if base_avg else 0.0

    return LearningCurveReport(
        total_incidents=total,
        baseline_avg_mttr=base_avg,
        memory_avg_mttr=mem_avg,
        mttr_reduction_pct=reduction,
        baseline_final_accuracy=steps[-1].baseline_accuracy,
        memory_final_accuracy=steps[-1].memory_accuracy,
        steps=steps,
    )
