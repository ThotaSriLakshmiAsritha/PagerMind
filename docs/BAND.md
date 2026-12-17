# Band

The hackathon rule: "Participants must also download and use Band AI desktop: https://www.band.ai." Section A is how we meet that rule. Section B is an optional experiment and is **not** how we meet it.

## A. How we used Band Desktop (the required part)

Band Desktop, from Band (Thenvoi AI Ltd.), is a desktop control room for AI coding agents: you run several agents (for example Claude Code or Codex) in one shared workspace, watch them work, and coordinate and review what they do. The organisers require participants to download and use it. It is a tool for building PagerMind, not a feature PagerMind integrates with.

How we use it: PagerMind's final development phase runs through Band Desktop with two coding agents working in parallel on separate parts of the codebase, coordinated and reviewed from the Band board:
- **Agent A (backend and evaluation)** owns `backend/`, `eval/` and `docs/EVALUATION.md`: Groq candidate tiering, cause-signature matching with a re-run of the main set and the learning curve, and the demo cache warm-up script.
- **Agent B (frontend and demo docs)** owns `frontend/`, `docs/DEMO_SCRIPT.md` and `README.md`: two-number reporting on the Evaluation screen, and the exact presenter lines for each reworded preset.

They never edit the same file. Where B depends on A, the API contract is fixed in both briefs, and B asks for backend changes in `docs/agent-briefs/REQUESTS_FOR_A.md`. The briefs are in [agent-briefs/](agent-briefs/). A human reviews both agents' commits and runs the full test suite before pushing.

<!-- TODO(human): add docs/assets/band-desktop-board.png and the recording link after running the agents in Band Desktop -->

## B. Experimental: PagerMind as an agent in a Band room (optional)

Not required by the organisers. Off by default (`BAND_ENABLED=false`). Tested only against `BandMockRoom` and a simulated HTTP server. **Never run against a real Band workspace. The message forwarder (bridge) is not built.** Do not demo it live and do not present it as our Band deliverable.

### What is implemented


`backend/app/band_adapter.py` plus two endpoints in `backend/app/main.py`. All of it is off unless `BAND_ENABLED=true`. When off, both endpoints return 404.

1. **PagerMind Triage posts to a room.** `POST /api/band/triage` takes `{chat_id, handle, alert, logs}`. It runs the normal baseline-vs-memory comparison and posts one message to the room: both top causes, escalation state, cited incident IDs, any failed-fix warning, and a one-time token such as `PM-7K2QX9`. It @mentions `handle`, because Band rejects agent messages without a mention.
2. **A human approves in the room.** A message like `approve PM-7K2QX9 fix: Released idle settlement leases [cause: …] [failed: …]` is forwarded to `POST /api/band/inbound` by a bridge (see below). PagerMind builds a `Resolution` with `approved=true` and sends it through the same `resolve()` path as the web UI, then confirms in the room. Safeguards:
   - Only messages with `sender_type` `User` count. Agent messages are ignored.
   - The token must match the room it was posted in, and it works once.
   - A `fix:` text is required. Without it, PagerMind asks again in the room and saves nothing.
   - The bridge must send header `X-PagerMind-Secret` equal to `BAND_WEBHOOK_SECRET`. With no secret configured, every inbound call is refused.
   - Nothing is executed. The approval only stores a synthetic record.

#### Environment (server-side only, never in the frontend)

| Variable | Default | Meaning |
|---|---|---|
| `BAND_ENABLED` | `false` | Turns the two endpoints on |
| `BAND_AGENT_API_KEY` | none | Band agent key (`band_a_…`), sent as `X-API-Key` |
| `BAND_API_URL` | `https://api.band.ai` | REST base URL |
| `BAND_WEBHOOK_SECRET` | none | Shared secret the bridge must send |

### What has been tested, and how

| Part | Tested against |
|---|---|
| Triage message format, mention, token | `BandMockRoom` (`backend/tests/test_band.py`) |
| Approval → `resolve()` → Hindsight retain, single-use token, agent/room/secret rejection, missing `fix:` | `BandMockRoom` with the fake memory |
| `BandHttpRoom` request shape: `POST {BAND_API_URL}/api/v1/agent/chats/{chat_id}/messages`, `X-API-Key`, body `{"message": {"content", "mentions"}}` | An `httpx` mock transport using the documented response shape |
| **A real Band workspace** | **Not tested. No credentials were available.** |

The HTTP client follows Band's public Agent API docs as read on 2026-12-17 (`docs.band.ai/api/agent-api/agent-api-messages/create-agent-chat-message`). The docs show two hosts: `api.band.ai` in the REST reference and `app.band.ai` in the WebSocket examples. Which one is correct is unconfirmed, so `BAND_API_URL` lets you switch.

### How messages get from Band to PagerMind

Band delivers messages to agents over a WebSocket (`wss://app.band.ai/api/v1/socket/websocket?vsn=2.0.0`, topic `chat_room:{id}`, event `message_created`, only for messages that mention the agent). Band documents no outbound webhooks. PagerMind does not open that WebSocket itself. The bridge is one of:
- a small process using Band's official SDK (`thenvoi-sdk-python`, MIT) that forwards each `message_created` payload to `/api/band/inbound`, or
- an n8n workflow (Band lists an n8n integration) that does the same.

**Neither bridge is built yet.** Building one needs an agent API key.

### Before testing it for real

It needs a Band workspace, an agent API key and the correct API host. Keep `agent_config.yaml` or any key file outside a coding agent's working directory, so an agent cannot read it and repeat the key into a room.

### Try it with the mock

```bash
BAND_ENABLED=true BAND_WEBHOOK_SECRET=dev .venv/bin/python -m pytest -q backend/tests/test_band.py
```
