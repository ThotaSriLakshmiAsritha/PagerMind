from datetime import UTC, datetime
from hashlib import sha256

from fastapi import FastAPI, HTTPException

from .evaluation import evaluate
from .groq_adapter import GroqTriage
from .hindsight_adapter import Memory, MemoryErrorResponse
from .models import Analysis, Incident, Resolution
from .service import compare
from .synthetic_data import ALERTS

app = FastAPI(title="PagerMind · synthetic triage")
memory = Memory()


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
    return {"retained": True, "incident_id": record.incident_id}


@app.get("/api/evaluation")
async def evaluation():
    return await evaluate(memory)
