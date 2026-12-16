import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal
from hashlib import sha256

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from .evaluation import evaluate, evaluate_learning_curve
from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .mental_models import load_cached_models, refresh_mental_models
from .models import (
    Alert,
    Analysis,
    CurateDraftRequest,
    DiffRequest,
    Incident,
    Resolution,
    ResolveIncidentRequest,
)
from .postmortem import ReviewQueue, synthesize_postmortem
from .service import compare, memory_diff
from .simulator import alert_stream, emit_alert
from .text import normalize_log_template
from .synthetic_data import ALERTS

log = logging.getLogger("pagermind")
memory = Memory()
queue = ReviewQueue()


@asynccontextmanager
async def lifespan(_app):
    yield
    await memory.close()


app = FastAPI(title="PagerMind · synthetic triage", lifespan=lifespan)


def ttl_cache(seconds: float):
    """Cache an async endpoint's result; invalidate() after writes."""

    def deco(fn):
        box = {"at": 0.0, "value": None}
        lock = asyncio.Lock()

        async def wrapper():
            async with lock:
                if box["value"] is None or time.monotonic() - box["at"] > seconds:
                    box["value"] = await fn()
                    box["at"] = time.monotonic()
                return box["value"]

        wrapper.invalidate = lambda: box.update(at=0.0, value=None)
        wrapper.__name__ = fn.__name__
        return wrapper

    return deco


def incident_id(alert: str, logs: str, cause: str) -> str:
    """The only place IDs are minted. Re-approving the same failure with
    reworded notes keeps one ID (and one vote) instead of creating a twin."""
    canon = json.dumps(
        {
            "a": normalize_log_template(alert).lower(),
            "l": normalize_log_template(logs).lower(),
            "c": cause.strip().lower(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return "INC-" + sha256(canon.encode()).hexdigest()[:10].upper()


def _incident_from_fields(
    *,
    alert: str,
    logs: str,
    root_cause: str,
    resolution: str,
    failed_fix: str | None,
    cause_key: str | None = None,
    supersedes: str | None = None,
) -> Incident:
    return Incident(
        alert=alert,
        logs=logs,
        root_cause=root_cause,
        resolution=resolution,
        failed_fix=failed_fix,
        cause_key=cause_key,
        supersedes=supersedes,
        source="review",
        incident_id=incident_id(alert, logs, cause_key or root_cause),
        date=datetime.now(UTC).date().isoformat(),
    )


async def _after_write():
    health_status.invalidate()
    mental_models_status.invalidate()
    try:
        await refresh_mental_models(memory)
    except Exception:
        log.warning("Refreshing mental models after a write failed", exc_info=True)


@app.get("/api/alerts")
def alerts():
    return ALERTS


@ttl_cache(10)
async def health_status():
    try:
        records = await memory.recall(
            "payment-service checkout gateway webhook incidents"
        )
        return {"available": True, "bank_id": memory.bank, "records": records}
    except MemoryErrorResponse as exc:
        return {
            "available": False,
            "bank_id": memory.bank,
            "records": [],
            "error": str(exc),
        }


@app.get("/api/health")
async def health():
    return await health_status()


@app.post("/api/analyze")
async def analyze(request: Analysis):
    baseline, recalled, error = await compare(
        request, memory, GroqTriage(), baseline_only=request.mode == "baseline"
    )
    return {"baseline": baseline, "memory": recalled, "error": error}


@app.post("/api/memory/diff")
def diff_results(request: DiffRequest):
    """What changed between two answers to the same alert (e.g. before and after an approval)."""
    return memory_diff(request.before, request.after)


@app.post("/api/analyze/reflect")
async def analyze_reflect(request: Alert):
    """Optional slow enrichment, called by the UI after the cards render."""
    summary = await memory.reflect(
        f"Given alert '{request.alert}' with logs '{request.logs}', summarize the most likely "
        "root cause, relevant past incident IDs, and failed fixes to avoid."
    )
    if not summary:
        return {
            "reflect_summary": None,
            "warning": "Hindsight reflect unavailable: the local server has no LLM configured.",
        }
    return {"reflect_summary": summary.strip(), "warning": None}


@app.post("/api/resolutions")
async def resolve(request: Resolution):
    if not request.approved:
        raise HTTPException(403, "Human approval is required.")
    record = _incident_from_fields(
        **request.model_dump(exclude={"approved", "outcome"})
    )
    try:
        await memory.retain(record)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc
    await _after_write()
    return {"retained": True, "incident_id": record.incident_id}


@app.post("/api/incidents/resolve")
async def resolve_incident(request: ResolveIncidentRequest):
    """Mark a synthetic incident resolved and auto-synthesize a post-mortem for human review."""
    draft = await synthesize_postmortem(request)
    queue.add_draft(draft)
    return draft


@app.get("/api/memory/pending")
def pending_memories():
    return {"items": queue.list_drafts()}


@app.post("/api/memory/{draft_id}/approve")
async def approve_memory(draft_id: str, edits: CurateDraftRequest | None = None):
    draft = queue.get_draft(draft_id)
    if not draft:
        raise HTTPException(404, "Post-mortem draft not found.")
    if draft.status == "rejected":
        raise HTTPException(409, "Rejected drafts cannot be approved.")
    if draft.retained_incident_id:
        return {"retained": True, "incident_id": draft.retained_incident_id, "draft": draft}

    root_cause = (edits.root_cause if edits and edits.root_cause else draft.root_cause)
    resolution = (edits.resolution if edits and edits.resolution else draft.resolution)
    failed_fix = (
        edits.failed_fix
        if edits and edits.failed_fix is not None
        else draft.failed_fix
    ) or None
    record = _incident_from_fields(
        alert=draft.alert,
        logs=draft.logs,
        root_cause=root_cause,
        resolution=resolution,
        failed_fix=failed_fix,
        cause_key=edits.cause_key if edits else None,
        supersedes=edits.supersedes if edits else None,
    )
    try:
        await memory.retain(record)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc

    updated = queue.approve_draft(draft_id, edits, record.incident_id)
    await _after_write()
    return {"retained": True, "incident_id": record.incident_id, "draft": updated}


@app.post("/api/memory/{draft_id}/reject")
def reject_memory(draft_id: str):
    draft = queue.get_draft(draft_id)
    if not draft:
        raise HTTPException(404, "Post-mortem draft not found.")
    if draft.retained_incident_id:
        raise HTTPException(409, "Already retained drafts cannot be rejected.")
    updated = queue.reject_draft(draft_id)
    return {"rejected": True, "draft": updated}


@ttl_cache(60)
async def mental_models_status():
    try:
        models = await refresh_mental_models(memory)
        return {"available": True, "bank_id": memory.bank, "models": models}
    except MemoryErrorResponse as exc:
        return {
            "available": False,
            "bank_id": memory.bank,
            "models": load_cached_models(),
            "error": str(exc),
        }


@app.get("/api/memory/models")
async def get_mental_models():
    return await mental_models_status()


@app.post("/api/memory/reflect")
async def trigger_reflection():
    if getattr(memory, "configure_bank", None):
        await memory.configure_bank()
    try:
        models = await refresh_mental_models(memory)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc
    mental_models_status.invalidate()
    return {"reflected": True, "bank_id": memory.bank, "models": models}


@app.get("/api/evaluation")
async def evaluation(set: Literal["main", "heldout"] = "main"):
    return await evaluate(set_name=set)


@app.get("/api/evaluation/learning-curve")
async def learning_curve():
    return await evaluate_learning_curve()


@app.post("/api/stream/emit")
def stream_emit(novel: bool = False):
    return emit_alert(novel=novel)


@app.get("/api/stream/alerts")
async def stream_alerts(interval: float = 4.0, count: int = 25):
    clamped_interval = max(0.5, min(interval, 30.0))
    clamped_count = max(1, min(count, 100))
    return StreamingResponse(
        alert_stream(interval_seconds=clamped_interval, max_events=clamped_count),
        media_type="text/event-stream",
    )
