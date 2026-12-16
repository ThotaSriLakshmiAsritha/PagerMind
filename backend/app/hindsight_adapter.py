import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from hindsight_client import Hindsight
from pydantic import ValidationError

from .models import Incident

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
TAG = "pagermind-v1"


class MemoryErrorResponse(Exception):
    pass


class Memory:
    def __init__(self):
        self.bank = os.getenv("HINDSIGHT_BANK_ID") or "pagermind-payment-service"
        self.url = os.getenv("HINDSIGHT_BASE_URL") or "http://127.0.0.1:8888"

    @asynccontextmanager
    async def connection(self, seconds):
        try:
            async with asyncio.timeout(seconds):
                client = Hindsight(
                    base_url=self.url,
                    api_key=os.getenv("HINDSIGHT_API_KEY") or None,
                    timeout=seconds,
                )
                try:
                    yield client
                finally:
                    await client.aclose()
        except MemoryErrorResponse:
            raise
        except Exception as exc:
            raise MemoryErrorResponse(
                "Hindsight unavailable. Check the API URL and credentials. For a new bank, run python -m backend.seed_memory."
            ) from exc

    async def retain(self, record: Incident):
        async with self.connection(90) as client:
            response = await client.aretain(
                bank_id=self.bank,
                document_id=record.incident_id,
                content=(
                    f"Synthetic payment-service incident {record.incident_id}. "
                    f"{record.alert}. Symptoms: {record.logs}. Cause: {record.root_cause}. "
                    f"Failed attempt: {record.failed_fix or 'none reported'}. "
                    f"Resolved: {record.resolution}"
                ),
                tags=[TAG],
                metadata={"incident": record.model_dump_json()},
                retain_async=False,
            )
            if not response.success or response.items_count != 1:
                raise MemoryErrorResponse("Hindsight did not confirm the write.")

    async def recall(self, query: str) -> list[Incident]:
        async with self.connection(15) as client:
            response = await client.arecall(
                bank_id=self.bank,
                query=query,
                types=["world", "experience"],
                tags=[TAG],
                tags_match="all_strict",
                max_tokens=4096,
            )
        records = {}
        for fact in response.results:
            try:
                record = Incident.model_validate_json((fact.metadata or {})["incident"])
            except (KeyError, ValidationError):
                continue
            if record.incident_id == fact.document_id:
                records[record.incident_id] = record
        if response.results and not records:
            raise MemoryErrorResponse(
                "Hindsight returned unverifiable sources. Check the demo bank."
            )
        return list(records.values())
