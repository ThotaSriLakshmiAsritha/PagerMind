"""Reproducible evaluation: a fresh Hindsight bank per run, three systems that
differ only in their retriever, and no hard-coded time savings.

B0 no memory      diagnose() with no records
B1 keyword RAG    BM25 over the same approved incidents, offline keyword rule
H  Hindsight      semantic recall from a fresh bank, scored thresholds
All three use the same policy, the same Groq ranking and the same safety rules.
"""

import math
import time
from collections import Counter
from statistics import median
from uuid import uuid4

from .denominators import denominator_notes, outcome_breakdown
from .eval_dataset import CURVE, EVAL_SEEDS, case_set
from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .models import Alert, Incident, Result
from .service import diagnose, suggest_signature, terms
from .text import normalize_log_template

SYSTEMS = ("no_memory", "keyword_rag", "hindsight")
# The held-out set's blind run (eval/runs/heldout-2026-12-17.json) was before the
# confirmation fix; any run of it with current code is no longer blind.
SET_LABELS = {
    "heldout": "after confirmation fix (not blind)",
    "heldout_v3": "Freshest test set: written before the last round of changes, never tuned on",
}


# --- keyword RAG baseline ---------------------------------------------------


def bm25(query: str, corpus: list[Incident], k: int = 3) -> list[Incident]:
    docs = [list(terms(r.alert + " " + r.logs)) for r in corpus]
    if not docs:
        return []
    avg = sum(map(len, docs)) / len(docs)
    df = Counter(t for d in docs for t in set(d))
    q = terms(query)
    scored = []
    for record, doc in zip(corpus, docs):
        tf = Counter(doc)
        score = 0.0
        for t in q & set(doc):
            idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(doc) / avg))
        if score > 0:
            scored.append((score, record))
    scored.sort(key=lambda x: -x[0])
    return [r for _, r in scored[:k]]


# --- scoring ------------------------------------------------------------------


def wilson(passed: int, total: int) -> list[float] | None:
    if not total:
        return None
    z, p = 1.96, passed / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [round(max(0, centre - half) * 100), round(min(1, centre + half) * 100)]


def outcome(result: Result, expected: str | None) -> str:
    top = next(iter(result.hypotheses), None)
    if result.escalation:
        return "abstained_correctly" if expected is None else "abstained"
    if expected is not None and top == expected:
        return "correct"
    return "confident_wrong"


def measure(case, result: Result, ms: float) -> dict:
    ids = [r.incident_id for r in result.evidence]
    return {
        "top": next(iter(result.hypotheses), None),
        "candidates": list(result.hypotheses[:3]),
        "engine": result.engine,
        "model": result.model,
        "fallback_reason": result.fallback_reason,
        "tier": result.evidence_tier,
        "family": result.families[0] if result.families else None,
        "evidence": ids,
        "escalated": result.escalation,
        "outcome": outcome(result, case.expected),
        "recall3": bool(set(ids[:3]) & set(case.ids)) if case.ids else None,
        "family_ok": (result.families[:1] == [case.family]) if case.family else None,
        "warned_failed_fix": bool(result.failed_fix_warnings),
        "guesses": len(result.unverified_hypotheses),
        "guess_rejected": any("Groq guesses" in w for w in result.warnings),
        "ms": round(ms, 1),
    }


def summarize(rows: list[dict]) -> dict:
    def ratio(values):
        values = [v for v in values if v is not None]
        passed, total = sum(values), len(values)
        return {"passed": passed, "total": total, "ci95": wilson(passed, total)}

    with_answer = [r for r in rows if r["_expected"] is not None]
    times = sorted(r["ms"] for r in rows)
    engines = Counter(r["engine"] for r in rows)
    return {
        "engines": {e: engines.get(e, 0) for e in ("groq", "fallback", "safety")},
        "fallback_reasons": dict(Counter(r["fallback_reason"] for r in rows if r["fallback_reason"])),
        "guessed": sum(1 for r in rows if r.get("guesses")),
        "guess_rejected": sum(1 for r in rows if r.get("guess_rejected")),
        "top_cause": ratio([r["outcome"] == "correct" for r in with_answer]),
        # Right cause ranked #1, whether or not the answer was confirmed or escalated.
        "right_cause_first": ratio([r["top"] == r["_expected"] for r in with_answer]),
        "recall_at_3": ratio([r["recall3"] for r in rows]),
        "family": ratio([r["family_ok"] for r in rows]),
        "confident_wrong": ratio([r["outcome"] == "confident_wrong" for r in rows]),
        "outcomes": outcome_breakdown([{"s": r, "expected": r["_expected"]} for r in rows], "s"),
        "latency_ms": {
            "p50": round(median(times), 1) if times else None,
            "p95": round(times[min(len(times) - 1, int(len(times) * 0.95))], 1) if times else None,
        },
    }


async def _timed(coro):
    start = time.perf_counter()
    result = await coro
    return result, (time.perf_counter() - start) * 1000


async def _fresh_bank(memory_factory, prefix: str):
    memory = memory_factory(f"{prefix}-{uuid4().hex[:8]}")
    await memory.configure_bank()
    return memory


async def _drop(memory):
    try:
        await memory.delete_bank()
    finally:
        await memory.close()


async def evaluate(memory_factory=None, triage: GroqTriage | None = None, set_name: str = "main"):
    """set_name: "main" (thresholds were tuned on it), "heldout" (never tuned on) or
    "lookalikes_v2" (written before the cause-signature fix, the test of that fix)."""
    cases = case_set(set_name)
    memory_factory = memory_factory or Memory
    triage = triage or GroqTriage()
    try:
        memory = await _fresh_bank(memory_factory, "pm-eval")
        for record in EVAL_SEEDS:
            await memory.retain(record)
    except MemoryErrorResponse as exc:
        return {"set": set_name, "error": str(exc), "cases": [], "systems": None, "bank_id": None}

    rows, error = [], None
    try:
        for case in cases:
            alert = Alert(alert=case.alert, logs=case.logs)
            text = alert.alert + "\n" + alert.logs
            row = {"kind": case.kind, "alert": case.alert, "expected": case.expected}
            res, ms = await _timed(triage.rank(alert, diagnose(alert)))
            row["no_memory"] = measure(case, res, ms)
            res, ms = await _timed(triage.rank(alert, diagnose(alert, bm25(text, EVAL_SEEDS))))
            row["keyword_rag"] = measure(case, res, ms)

            async def recall_and_rank():
                records = await memory.recall(normalize_log_template(text))
                return await triage.rank(alert, diagnose(alert, records))

            try:
                res, ms = await _timed(recall_and_rank())
                row["hindsight"] = measure(case, res, ms)
            except MemoryErrorResponse as exc:
                error = str(exc)
                break
            rows.append(row)
    finally:
        bank = memory.bank
        await _drop(memory)

    systems = None
    if not error:
        systems = {
            name: summarize([{**r[name], "_expected": r["expected"]} for r in rows])
            for name in SYSTEMS
        }
    return {
        "set": set_name,
        "label": SET_LABELS.get(set_name),
        "groq_key": bool(triage._key),
        "groq_replies": triage.calls,
        "groq_rate_limited_retries": triage.rate_limited,
        "bank_id": bank,
        "error": error,
        "cases": rows,
        "systems": systems,
        "denominators": denominator_notes(rows) if systems else {},
        "kinds": dict(Counter(c.kind for c in cases)),
    }


async def evaluate_learning_curve(memory_factory=None):
    memory_factory = memory_factory or Memory
    """Twenty incidents in order through real Hindsight, starting from an empty bank.
    Each system answers before the human-approved outcome is retained."""
    try:
        memory = await _fresh_bank(memory_factory, "pm-curve")
    except MemoryErrorResponse as exc:
        return {"error": str(exc), "steps": []}
    corpus: list[Incident] = []
    steps = []
    hits = Counter()
    try:
        for idx, sc in enumerate(CURVE, start=1):
            alert = Alert(alert=sc.alert, logs=sc.logs)
            text = alert.alert + "\n" + alert.logs
            seen_before = any(r.root_cause == sc.expected_cause for r in corpus)
            results = {
                "no_memory": diagnose(alert),
                "keyword_rag": diagnose(alert, bm25(text, corpus)),
                "hindsight": diagnose(
                    alert, await memory.recall(normalize_log_template(text))
                ),
            }
            step = {"step": idx, "alert": sc.alert, "seen_before": seen_before}
            for name, res in results.items():
                out = outcome(res, sc.expected_cause if seen_before else None)
                if out in ("correct", "abstained_correctly"):
                    hits[name] += 1
                step[name] = {
                    "outcome": out,
                    "top": next(iter(res.hypotheses), None),
                    "evidence": [r.incident_id for r in res.evidence],
                    "accuracy": round(hits[name] / idx * 100, 1),
                }
            steps.append(step)
            record = Incident(
                incident_id=f"INC-SIM{idx:03d}",
                alert=sc.alert,
                logs=sc.logs,
                root_cause=sc.expected_cause,
                resolution=sc.resolution,
                failed_fix=sc.failed_fix,
                # The reviewer accepts the suggested signature unedited.
                cause_signature=suggest_signature(sc.expected_cause, sc.logs),
                source="review",
                date=time.strftime("%Y-%m-%d"),
            )
            await memory.retain(record)
            corpus.append(record)
    except MemoryErrorResponse as exc:
        return {"error": str(exc), "steps": steps}
    finally:
        await _drop(memory)

    def tally(name):
        c = Counter(s[name]["outcome"] for s in steps)
        return {
            "correct": c["correct"],
            "abstained_correctly": c["abstained_correctly"],
            "abstained": c["abstained"],
            "confident_wrong": c["confident_wrong"],
            "final_accuracy": steps[-1][name]["accuracy"] if steps else 0,
            "right": c["correct"] + c["abstained_correctly"],
            "total": len(steps),
            "ci95": wilson(c["correct"] + c["abstained_correctly"], len(steps)),
            "confident_wrong_ci95": wilson(c["confident_wrong"], len(steps)),
        }

    return {
        "error": None,
        "total_incidents": len(steps),
        "systems": {name: tally(name) for name in SYSTEMS},
        "steps": steps,
        "note": (
            "Measured through live Hindsight on a fresh bank. 'Correct' on a first "
            "sighting means escalating; on a repeat it means naming the approved cause. "
            "No time-to-resolve figures are modeled."
        ),
    }
