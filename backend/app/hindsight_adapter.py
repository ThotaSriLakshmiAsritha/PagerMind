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

BANK_MISSION = (
    "I am a cautious payment-service incident response engineer. "
    "I prioritize evidence from reviewed post-mortems, highlight failed fixes so they are never repeated, "
    "and always escalate when symptoms are novel or historical reports conflict."
)

BANK_DIRECTIVES = [
    (
        "no-auto-remediation",
        "Never execute or suggest automatic production remediation; recommend read-only diagnostic checks only.",
    ),
    (
        "cite-incident-ids",
        "Always cite exact INC-* incident IDs from recalled evidence when explaining hypotheses.",
    ),
    (
        "surface-failed-fixes",
        "Explicitly warn responders about any failed_fix recorded on matching past incidents.",
    ),
]

MENTAL_MODEL_SPECS = [
    (
        "mm-payment-patterns",
        "Payment Service Failure Patterns",
        "What recurring failure patterns affect payment-service, which components are fragile, and which fixes worked or failed?",
    ),
    (
        "mm-avoid-failed-fixes",
        "Failed Fixes to Avoid",
        "Which attempted fixes failed in past payment-service incidents and why should responders avoid repeating them?",
    ),
]


class MemoryErrorResponse(Exception):
    pass


class Memory:
    supports_reflect = True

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

    async def configure_bank(self) -> bool:
        """Idempotently set bank mission, skeptical disposition, observations, and safety directives."""
        try:
            async with self.connection(15) as client:
                await client.acreate_bank(
                    bank_id=self.bank,
                    name="PagerMind Payment Service",
                    mission=BANK_MISSION,
                    disposition_skepticism=4,
                    disposition_literalism=5,
                    disposition_empathy=2,
                    enable_observations=True,
                    reflect_mission=BANK_MISSION,
                )
                existing = await client.alist_directives(bank_id=self.bank)
                items = getattr(existing, "items", None) or getattr(existing, "directives", None) or []
                names = {getattr(d, "name", None) for d in items}
                for name, content in BANK_DIRECTIVES:
                    if name not in names:
                        await client.acreate_directive(
                            bank_id=self.bank,
                            name=name,
                            content=content,
                            priority=10,
                            tags=[TAG],
                        )
            return True
        except Exception:
            return False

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

    async def reflect(self, query: str) -> str | None:
        """Ask Hindsight reflect when the Hindsight server has an LLM configured; otherwise return None."""
        try:
            async with self.connection(15) as client:
                response = await client.areflect(
                    bank_id=self.bank,
                    query=query,
                    budget="low",
                    tags=[TAG],
                    tags_match="all_strict",
                    include_facts=True,
                )
            text = (getattr(response, "text", None) or "").strip()
            return text or None
        except Exception:
            return None

    async def sync_native_mental_models(self) -> list[dict]:
        """Create or refresh Hindsight native mental models when server LLM is active; otherwise return []."""
        try:
            async with self.connection(20) as client:
                listed = await client.alist_mental_models(
                    bank_id=self.bank, tags=[TAG], detail="full"
                )
                existing_items = getattr(listed, "items", None) or []
                by_id = {getattr(item, "id", None): item for item in existing_items}
                synced = []
                for model_id, name, source_query in MENTAL_MODEL_SPECS:
                    if model_id not in by_id:
                        await client.acreate_mental_model(
                            bank_id=self.bank,
                            id=model_id,
                            name=name,
                            source_query=source_query,
                            tags=[TAG],
                        )
                    refreshed = await client.arefresh_mental_model(
                        bank_id=self.bank, mental_model_id=model_id
                    )
                    detail = await client.aget_mental_model(
                        bank_id=self.bank, mental_model_id=model_id, detail="full"
                    )
                    content = (getattr(detail, "content", None) or "").strip()
                    if content:
                        synced.append(
                            {
                                "id": model_id,
                                "name": name,
                                "content": content,
                                "updated_at": str(
                                    getattr(detail, "last_refreshed_at", None)
                                    or getattr(refreshed, "created_at", "")
                                ),
                            }
                        )
                return synced
        except Exception:
            return []
