"""Python asyncio live alert stream generator for synthetic payment-service alerts."""

import asyncio
from datetime import UTC, datetime
from itertools import cycle
from uuid import uuid4

from .models import StreamAlert

KNOWN_TEMPLATES = [
    {
        "alert": "Checkout latency spike",
        "severity": "SEV-1",
        "novel": False,
        "logs": (
            "{ts} WARN  checkout p99 latency 4.8s (limit 1.2s)\n"
            "{ts} ERROR db_pool acquire timeout • active 50/50\n"
            "{ts} ERROR POST /checkout 503 • worker=settlement"
        ),
    },
    {
        "alert": "Gateway requests throttled",
        "severity": "SEV-2",
        "novel": False,
        "logs": (
            "{ts} WARN  gateway retry burst • attempt=6\n"
            "{ts} ERROR provider HTTP 429 • quota exceeded"
        ),
    },
    {
        "alert": "Webhook delivery delayed",
        "severity": "SEV-2",
        "novel": False,
        "logs": (
            "{ts} WARN  webhook queue lag 180s\n"
            "{ts} ERROR consumer stalled • partition=3"
        ),
    },
]

NOVEL_TEMPLATES = [
    {
        "alert": "Webhook TLS handshake failed",
        "severity": "SEV-1",
        "novel": True,
        "logs": (
            "15:04:11 ERROR tls verify failed • partner webhook endpoint\n"
            "15:04:12 WARN  truststore certificate bundle expired • code=CERT_EXPIRED"
        ),
    },
    {
        "alert": "Receipt export delayed",
        "severity": "SEV-2",
        "novel": True,
        "logs": (
            "16:42:01 WARN  receipt renderer waiting for font bundle\n"
            "16:42:02 ERROR export stalled • pdf_worker=idle"
        ),
    },
]

_known_cycle = cycle(KNOWN_TEMPLATES)
_novel_cycle = cycle(NOVEL_TEMPLATES)


def emit_alert(*, novel: bool = False, cycles=None) -> StreamAlert:
    """Create a single timestamped synthetic StreamAlert."""
    known, fresh = cycles or (_known_cycle, _novel_cycle)
    template = next(fresh if novel else known)
    now = datetime.now(UTC)
    ts = now.strftime("%H:%M:%S")
    return StreamAlert(
        stream_id="EVT-" + uuid4().hex[:8].upper(),
        alert=template["alert"],
        severity=template["severity"],
        novel=template["novel"],
        logs=template["logs"].format(ts=ts),
        timestamp=now.isoformat(timespec="seconds"),
    )


async def alert_stream(interval_seconds: float = 4.0, max_events: int = 25):
    """Yield SSE-formatted synthetic alerts on an asyncio timer.
    Each connection gets its own position in the templates."""
    cycles = (cycle(KNOWN_TEMPLATES), cycle(NOVEL_TEMPLATES))
    for idx in range(max_events):
        # Emit a novel alert every 4th event so escalation -> learning -> recall is observable
        alert = emit_alert(novel=(idx % 4 == 3), cycles=cycles)
        yield f"event: alert\ndata: {alert.model_dump_json()}\n\n"
        await asyncio.sleep(interval_seconds)
