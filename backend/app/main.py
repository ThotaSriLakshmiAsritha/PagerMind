from datetime import UTC, datetime
from hashlib import sha256

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from .evaluation import evaluate, evaluate_learning_curve
from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .mental_models import load_cached_models, refresh_mental_models
from .models import (
    Analysis,
    CurateDraftRequest,
    Incident,
    Resolution,
    ResolveIncidentRequest,
)
from .postmortem import ReviewQueue, synthesize_postmortem
from .service import compare
from .simulator import alert_stream, emit_alert
from .synthetic_data import ALERTS

app = FastAPI(title="PagerMind · synthetic triage")
memory = Memory()
queue = ReviewQueue()


def _incident_from_fields(
    *,
    alert: str,
    logs: str,
    root_cause: str,
    resolution: str,
    failed_fix: str | None,
) -> Incident:
    payload = {
        "alert": alert,
        "logs": logs,
        "root_cause": root_cause,
        "resolution": resolution,
        "failed_fix": failed_fix,
        "approved": True,
        "outcome": "resolved",
    }
    key = sha256(
        Resolution(**payload).model_dump_json().encode()
    ).hexdigest()[:10].upper()
    return Incident(
        alert=alert,
        logs=logs,
        root_cause=root_cause,
        resolution=resolution,
        failed_fix=failed_fix,
        source="review",
        incident_id="INC-" + key,
        date=datetime.now(UTC).date().isoformat(),
    )


@app.get("/api/alerts")
def alerts():
    return ALERTS


@app.get("/api/health")
async def health():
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


@app.post("/api/analyze")
async def analyze(request: Analysis):
    baseline, recalled, error = await compare(
        request, memory, GroqTriage(), baseline_only=request.mode == "baseline"
    )
    return {"baseline": baseline, "memory": recalled, "error": error}


@app.post("/api/resolutions")
async def resolve(request: Resolution):
    if not request.approved:
        raise HTTPException(403, "Human approval is required.")
    key = sha256(request.model_dump_json().encode()).hexdigest()[:10].upper()
    record = Incident(
        **request.model_dump(exclude={"approved"}),
        source="review",
        incident_id="INC-" + key,
        date=datetime.now(UTC).date().isoformat(),
    )
    try:
        await memory.retain(record)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc
    try:
        await refresh_mental_models(memory)
    except Exception:
        pass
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
    )
    try:
        await memory.retain(record)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc

    updated = queue.approve_draft(draft_id, edits, record.incident_id)
    try:
        await refresh_mental_models(memory)
    except Exception:
        pass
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


@app.get("/api/memory/models")
async def get_mental_models():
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


@app.post("/api/memory/reflect")
async def trigger_reflection():
    if getattr(memory, "configure_bank", None):
        await memory.configure_bank()
    try:
        models = await refresh_mental_models(memory)
    except MemoryErrorResponse as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"reflected": True, "bank_id": memory.bank, "models": models}


@app.get("/api/evaluation")
async def evaluation():
    return await evaluate(memory)


@app.get("/api/evaluation/learning-curve")
def learning_curve():
    return evaluate_learning_curve()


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
