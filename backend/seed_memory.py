import asyncio

from .app.hindsight_adapter import Memory, MemoryErrorResponse
from .app.synthetic_data import SEEDS


async def seed():
    memory = Memory()
    for record in SEEDS:
        await memory.retain(record)
        print("Retained", record.incident_id, flush=True)
    found = await memory.recall("payment-service checkout gateway webhook incidents")
    missing = {r.incident_id for r in SEEDS} - {r.incident_id for r in found}
    if missing:
        raise MemoryErrorResponse(
            f"Preflight failed. Missing recalled records: {sorted(missing)}"
        )
    print("Verified all four seed incidents through Hindsight recall.")


if __name__ == "__main__":
    try:
        asyncio.run(seed())
    except MemoryErrorResponse as error:
        raise SystemExit(str(error)) from error
