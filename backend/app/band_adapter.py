"""Band (band.ai) bridge: PagerMind Triage posts results into a room, and a
human's approval message in that room goes through the normal approval path.

Off by default (BAND_ENABLED=false). Credentials come from the environment only.
BandHttpRoom follows Band's documented Agent REST API (docs.band.ai, read
2026-12-17) but has NOT been run against a live Band workspace. Tests use
BandMockRoom, which has the same interface.

Receiving messages: Band delivers agent messages over a WebSocket
(chat_room:{id}, event message_created) and documents no webhooks. PagerMind
therefore exposes POST /api/band/inbound for a bridge (Band SDK process, n8n,
or the mock) to forward room messages to.
"""

import hmac
import os
import re
import secrets
from dataclasses import dataclass, field
from typing import Protocol

import httpx2

from .models import Result


def enabled() -> bool:
    return os.getenv("BAND_ENABLED", "false").strip().lower() == "true"


class BandRoom(Protocol):
    async def send_message(self, chat_id: str, content: str, mentions: list[dict]) -> str: ...


@dataclass
class BandMockRoom:
    """In-memory stand-in with the same interface as BandHttpRoom."""

    sent: list[dict] = field(default_factory=list)

    async def send_message(self, chat_id: str, content: str, mentions: list[dict]) -> str:
        # Mirror Band's documented validation: at least one mention, and every
        # @handle in the text must be listed.
        if not mentions:
            raise ValueError("mentions_required")
        for m in mentions:
            if "@" + m["handle"] not in content:
                raise ValueError("handle_not_in_content")
        msg_id = f"mock-{len(self.sent) + 1}"
        self.sent.append({"id": msg_id, "chat_id": chat_id, "content": content, "mentions": mentions})
        return msg_id


class BandHttpRoom:
    """POST /api/v1/agent/chats/{chat_id}/messages with X-API-Key (agent key)."""

    def __init__(self, transport=None):
        self.base = os.getenv("BAND_API_URL", "https://api.band.ai").rstrip("/")
        self.key = os.getenv("BAND_AGENT_API_KEY", "").strip()
        self._transport = transport
        if not self.key:
            raise RuntimeError("BAND_AGENT_API_KEY is not set")

    async def send_message(self, chat_id: str, content: str, mentions: list[dict]) -> str:
        async with httpx2.AsyncClient(transport=self._transport, timeout=10, trust_env=False) as client:
            response = await client.post(
                f"{self.base}/api/v1/agent/chats/{chat_id}/messages",
                headers={"X-API-Key": self.key},
                json={"message": {"content": content, "mentions": mentions}},
            )
            response.raise_for_status()
            return response.json()["data"]["id"]


def default_room() -> BandRoom:
    return BandHttpRoom()


# --- message formats ---------------------------------------------------------


def format_triage(token: str, alert: str, baseline: Result, memory: Result | None, handle: str) -> str:
    def side(name: str, r: Result | None) -> str:
        if r is None:
            return f"{name}: memory unavailable"
        top = r.hypotheses[0] if r.hypotheses else "no diagnosis"
        cites = ", ".join(e.incident_id for e in r.evidence[:2]) or "none"
        state = "ESCALATE" if r.escalation else "review"
        return f"{name}: {top} [{state}; evidence {cites}]"

    lines = [
        f"@{handle} PagerMind triage {token} for '{alert}' (synthetic)",
        side("Baseline", baseline),
        side("With Hindsight", memory),
    ]
    if memory and memory.failed_fix_warnings:
        lines.append("Do not repeat: " + " | ".join(memory.failed_fix_warnings))
    lines.append(
        f"Read-only suggestions only. To record the outcome reply: approve {token} fix: <what resolved it> "
        "[cause: <root cause>] [failed: <what did not work>]"
    )
    return "\n".join(lines)


APPROVE = re.compile(
    r"\bapprove\s+(?P<token>PM-[A-Z0-9]{6})\b(?P<rest>.*)", re.IGNORECASE | re.DOTALL
)


def _field(rest: str, name: str) -> str | None:
    m = re.search(rf"\b{name}:\s*(.+?)(?=\s+\b(?:fix|cause|failed):|$)", rest, re.IGNORECASE | re.DOTALL)
    return m.group(1).strip() if m else None


def parse_approval(content: str) -> dict | None:
    m = APPROVE.search(content)
    if not m:
        return None
    rest = m.group("rest")
    return {
        "token": m.group("token").upper(),
        "resolution": _field(rest, "fix"),
        "root_cause": _field(rest, "cause"),
        "failed_fix": _field(rest, "failed"),
    }


def new_token() -> str:
    return "PM-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))


def check_secret(provided: str | None) -> bool:
    expected = os.getenv("BAND_WEBHOOK_SECRET", "")
    return bool(expected) and provided is not None and hmac.compare_digest(provided, expected)
