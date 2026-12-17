import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal
from hashlib import sha256

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from . import band_adapter, groq_adapter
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
from .service import compare, get_verifier, memory_diff, suggest_claim, suggest_signature, verifier_mode
from .simulator import alert_stream, emit_alert
from .text import normalize_log_template
from .synthetic_data import ALERTS

log = logging.getLogger("pagermind")
memory = Memory()
queue = ReviewQueue()


@asynccontextmanager
async def lifespan(_app):
    if verifier_mode() == "nli":
        # Loads the cached model once and warms it up; logs a warning and fails
        # closed (every check UNCONFIRMED) if the model is missing.
        verifier = get_verifier()
        log.info("Verifier mode nli, model %s", "loaded" if verifier.predict else "MISSING (fail closed)")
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
    cause_signature: list[str] | None = None,
    confirming_claim: str | None = None,
    disconfirming_claim: str | None = None,
) -> Incident:
    if cause_signature is None:
        cause_signature = suggest_signature(root_cause, logs)
    if confirming_claim is None:
        confirming_claim = suggest_claim(root_cause)
    return Incident(
        cause_signature=cause_signature,
        confirming_claim=confirming_claim,
        disconfirming_claim=disconfirming_claim or "",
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
    status = await health_status()
    return {
        **status,
        # Groq replies received by this server process, and the daily requests
        # left as of the last reply (Groq's x-ratelimit-remaining-requests).
        "groq": {
            "key_set": bool(os.getenv("GROQ_API_KEY", "").strip()),
            "replies": groq_adapter.STATS["replies"],
            "remaining_requests": groq_adapter.STATS["remaining_requests"],
        },
    }


@app.post("/api/analyze")
async def analyze(request: Analysis):
    baseline, recalled, error = await compare(
        request, memory, GroqTriage(), baseline_only=request.mode == "baseline"
    )
    return {"baseline": baseline, "memory": recalled, "error": error}


class SignatureRequest(BaseModel):
    root_cause: str = Field(max_length=140)
    logs: str = Field(max_length=1500)


@app.post("/api/signature/suggest")
def signature_suggest(request: SignatureRequest):
    """Prefill for the reviewer: a log pattern that would confirm this cause next time."""
    return {"cause_signature": suggest_signature(request.root_cause, request.logs),
            "confirming_claim": suggest_claim(request.root_cause)}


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
        cause_signature=(
            edits.cause_signature
            if edits and edits.cause_signature is not None
            else draft.cause_signature or None
        ),
        confirming_claim=(
            edits.confirming_claim
            if edits and edits.confirming_claim is not None
            else draft.confirming_claim or None
        ),
        disconfirming_claim=(
            edits.disconfirming_claim
            if edits and edits.disconfirming_claim is not None
            else draft.disconfirming_claim
        ),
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
async def evaluation(set: Literal["main", "heldout", "lookalikes_v2", "heldout_v3", "v4"] = "main", groq: bool = False):
    """Rules-only unless groq=true: one UI click would otherwise spend about half
    of the free tier's 100 requests a day. Groq runs: backend/run_eval.py."""
    triage = GroqTriage()
    if not groq:
        triage._disabled = "Groq off for UI evaluations (saves the daily quota)"
    return await evaluate(set_name=set, triage=triage)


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


# --- Band bridge (off unless BAND_ENABLED=true) -----------------------------

band_room = None
band_pending: dict[str, dict] = {}


def _band_room():
    global band_room
    if band_room is None:
        band_room = band_adapter.default_room()
    return band_room


def _require_band():
    if not band_adapter.enabled():
        raise HTTPException(404, "Band integration is disabled (BAND_ENABLED=false).")


class BandTriageRequest(Alert):
    chat_id: str
    handle: str  # the on-call human's Band handle; Band requires an @mention


class BandMessage(BaseModel):
    id: str | None = None
    content: str
    sender_type: str
    sender_id: str | None = None
    sender_name: str | None = None


class BandInbound(BaseModel):
    chat_id: str
    message: BandMessage


@app.post("/api/band/triage")
async def band_triage(request: BandTriageRequest):
    """Run the normal comparison and post it to a Band room."""
    _require_band()
    alert = Alert(alert=request.alert, logs=request.logs)
    baseline, with_memory, error = await compare(alert, memory, GroqTriage())
    token = band_adapter.new_token()
    content = band_adapter.format_triage(token, alert.alert, baseline, with_memory, request.handle)
    try:
        message_id = await _band_room().send_message(
            request.chat_id, content, [{"handle": request.handle}]
        )
    except Exception as exc:
        log.warning("Posting to Band failed", exc_info=True)
        raise HTTPException(502, f"Band post failed: {type(exc).__name__}") from exc
    band_pending[token] = {
        "chat_id": request.chat_id,
        "alert": alert.alert,
        "logs": alert.logs,
        "handle": request.handle,
        "suggested_cause": (with_memory or baseline).hypotheses[0]
        if (with_memory or baseline).hypotheses
        else None,
    }
    return {"token": token, "message_id": message_id, "memory_error": error}


@app.post("/api/band/inbound")
async def band_inbound(
    request: BandInbound, x_pagermind_secret: str | None = Header(default=None)
):
    """Called by a bridge with a room message. Only a human's explicit
    'approve <token> fix: ...' retains anything, through the normal approval path."""
    _require_band()
    if not band_adapter.check_secret(x_pagermind_secret):
        raise HTTPException(401, "Bad or missing X-PagerMind-Secret.")
    if request.message.sender_type.lower() != "user":
        return {"ignored": "only human (User) messages can approve"}
    parsed = band_adapter.parse_approval(request.message.content)
    if not parsed:
        return {"ignored": "no approve command"}
    pending = band_pending.get(parsed["token"])
    if not pending or pending["chat_id"] != request.chat_id:
        return {"ignored": "unknown token for this room"}
    root_cause = parsed["root_cause"] or pending["suggested_cause"]
    if not parsed["resolution"] or not root_cause:
        reply = f"@{pending['handle']} {parsed['token']} not saved: add 'fix: <what resolved it>'" + (
            "" if root_cause else " and 'cause: <root cause>'"
        )
        await _band_room().send_message(request.chat_id, reply, [{"handle": pending["handle"]}])
        return {"retained": False, "reason": "missing fields"}
    try:
        resolution = Resolution(
            alert=pending["alert"],
            logs=pending["logs"],
            root_cause=root_cause[:140],
            resolution=parsed["resolution"][:500],
            failed_fix=(parsed["failed_fix"] or None) and parsed["failed_fix"][:500],
            approved=True,  # an explicit human approve command in the room
        )
    except Exception as exc:
        raise HTTPException(422, "Approval fields are invalid.") from exc
    saved = await resolve(resolution)
    band_pending.pop(parsed["token"], None)
    await _band_room().send_message(
        request.chat_id,
        f"@{pending['handle']} Saved {saved['incident_id']} to Hindsight from {parsed['token']}.",
        [{"handle": pending["handle"]}],
    )
    return saved
