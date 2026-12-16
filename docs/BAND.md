# Band integration

[Band](https://band.ai) (by Thenvoi AI) is a platform where agents and people work together in shared rooms. It also ships a desktop app ("Band for Developers") for managing coding agents. **The organisers have not said which of these they expect PagerMind to use.** This page says exactly what exists.

## What is implemented

`backend/app/band_adapter.py` plus two endpoints in `backend/app/main.py`. All of it is off unless `BAND_ENABLED=true`. When off, both endpoints return 404.

1. **PagerMind Triage posts to a room.** `POST /api/band/triage` takes `{chat_id, handle, alert, logs}`. It runs the normal baseline-vs-memory comparison and posts one message to the room: both top causes, escalation state, cited incident IDs, any failed-fix warning, and a one-time token such as `PM-7K2QX9`. It @mentions `handle`, because Band rejects agent messages without a mention.
2. **A human approves in the room.** A message like `approve PM-7K2QX9 fix: Released idle settlement leases [cause: …] [failed: …]` is forwarded to `POST /api/band/inbound` by a bridge (see below). PagerMind builds a `Resolution` with `approved=true` and sends it through the same `resolve()` path as the web UI, then confirms in the room. Safeguards:
   - Only messages with `sender_type` `User` count. Agent messages are ignored.
   - The token must match the room it was posted in, and it works once.
   - A `fix:` text is required. Without it, PagerMind asks again in the room and saves nothing.
   - The bridge must send header `X-PagerMind-Secret` equal to `BAND_WEBHOOK_SECRET`. With no secret configured, every inbound call is refused.
   - Nothing is executed. The approval only stores a synthetic record.

### Environment (server-side only, never in the frontend)

| Variable | Default | Meaning |
|---|---|---|
| `BAND_ENABLED` | `false` | Turns the two endpoints on |
| `BAND_AGENT_API_KEY` | none | Band agent key (`band_a_…`), sent as `X-API-Key` |
| `BAND_API_URL` | `https://api.band.ai` | REST base URL |
| `BAND_WEBHOOK_SECRET` | none | Shared secret the bridge must send |

## What has been tested, and how

| Part | Tested against |
|---|---|
| Triage message format, mention, token | `BandMockRoom` (`backend/tests/test_band.py`) |
| Approval → `resolve()` → Hindsight retain, single-use token, agent/room/secret rejection, missing `fix:` | `BandMockRoom` with the fake memory |
| `BandHttpRoom` request shape: `POST {BAND_API_URL}/api/v1/agent/chats/{chat_id}/messages`, `X-API-Key`, body `{"message": {"content", "mentions"}}` | An `httpx` mock transport using the documented response shape |
| **A real Band workspace** | **Not tested. No credentials were available.** |

The HTTP client follows Band's public Agent API docs as read on 2026-12-17 (`docs.band.ai/api/agent-api/agent-api-messages/create-agent-chat-message`). The docs show two hosts: `api.band.ai` in the REST reference and `app.band.ai` in the WebSocket examples. Which one is correct is unconfirmed, so `BAND_API_URL` lets you switch.

## How messages get from Band to PagerMind

Band delivers messages to agents over a WebSocket (`wss://app.band.ai/api/v1/socket/websocket?vsn=2.0.0`, topic `chat_room:{id}`, event `message_created`, only for messages that mention the agent). Band documents no outbound webhooks. PagerMind does not open that WebSocket itself. The bridge is one of:
- a small process using Band's official SDK (`thenvoi-sdk-python`, MIT) that forwards each `message_created` payload to `/api/band/inbound`, or
- an n8n workflow (Band lists an n8n integration) that does the same.

**Neither bridge is built yet.** Building one needs an agent API key.

## What the organisers need to confirm

1. Do they mean Band rooms (agents and people collaborating) or the Band for Developers desktop app? If it's the desktop app, the honest integration is using it to run the coding agents that build PagerMind, not a product feature.
2. Workspace and agent credentials for a live test, and the correct API host.
3. Whether a forwarding bridge (SDK process or n8n) is acceptable, or whether they expect PagerMind to hold the WebSocket itself.

## Try it with the mock

```bash
BAND_ENABLED=true BAND_WEBHOOK_SECRET=dev .venv/bin/python -m pytest -q backend/tests/test_band.py
```
