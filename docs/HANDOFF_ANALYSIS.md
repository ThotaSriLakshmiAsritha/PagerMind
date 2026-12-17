> **SUPERSEDED (2026-12-17).** This was written before the `demo-prep` fixes. The current design is in [ARCHITECTURE.md](ARCHITECTURE.md) and the measured results are in [EVALUATION.md](EVALUATION.md). Claims that are no longer true are struck through. In particular, the "42.9% MTTR reduction" was computed from hard-coded minutes and has been removed; there are no time-to-resolve figures anywhere now.

# PagerMind — Full Project Analysis (for AI reviewers)

> Purpose of this file: give another AI (or engineer) everything it needs to suggest improvements and fixes without reading the whole repo first. Facts below were verified against the code on 2026-12-17. Where something is my judgement, it is marked **[Assessment]**.

---

## 1. What the project is

**PagerMind** is a hackathon demo of an *incident-triage assistant that learns from past incidents*.

- Domain: a **fictional** `payment-service`. All alerts, logs and incidents are synthetic.
- Core claim: an AI triage assistant **with persistent memory** (Hindsight) gives better, more specific diagnoses on repeat incidents than the same assistant **without memory**.
- The demo shows both answers side by side for the same alert, then shows the memory side improving after a human approves a resolution.
- Hard safety boundaries (by design): no real systems, no tool execution, no auto-remediation, no paging. Output is ranked hypotheses + read-only diagnostic checks, always `approval_required = true`. Ambiguous / missing / conflicting evidence → escalate to a human.

Hackathon requirements (from README/OPEN_QUESTIONS): GitHub repo, live walkthrough, demo video, memory explanation, plus per-participant article/social post/video. ~~**Band AI desktop** usage is required by organizers but its role is undefined and **not integrated**.~~ Resolved: Band Desktop is a development tool, see [BAND.md](BAND.md).

---

## 2. Tech stack

| Layer | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, `httpx2`, `python-dotenv` |
| Memory | Hindsight (`hindsight-api-slim==1.3.2`, local, embedded Postgres "pg0", MiniLM ONNX embeddings, reciprocal-rank-fusion, flashrank reranker), accessed via `hindsight_client` Python SDK |
| LLM | Groq Chat Completions, model `openai/gpt-oss-120b`, temperature 0, `reasoning_effort: low`, strict JSON schema output. Raw HTTP, no SDK |
| Frontend | React + TypeScript + Vite (proxy `/api` → FastAPI), Inter font, plain CSS (~1,170 lines) |
| Tests | pytest (37 pass, 1 skipped live test), Playwright (`frontend/tests/demo.spec.ts`) |
| Run | 3 processes: Hindsight :8888, FastAPI :8000, Vite :5173 — or `docker compose up --build` |

Ports in Playwright test: API 8077, Vite 5187.

---

## 3. Repository map

```
backend/
  app/
    main.py              FastAPI app, 15 endpoints, approval gate, ID hashing
    models.py            Pydantic contracts (Alert, Resolution, Incident, Result, PostMortemDraft, MentalModel*, StreamAlert, LearningCurve*)
    service.py           compare() + diagnose(): the rule-based decision policy (core logic)
    groq_adapter.py      GroqTriage.rank(): sends candidates to Groq, validates reply
    hindsight_adapter.py Memory: retain / recall / reflect / configure_bank / native mental models
    postmortem.py        Auto post-mortem draft (Groq or rules) + JSON-file ReviewQueue
    mental_models.py     Per-service "health knowledge" (Hindsight reflect → Groq → rules fallback), cached
    simulator.py         Synthetic alert generator + SSE stream
    synthetic_data.py    4 seed incidents (INC-104, INC-097, INC-088, INC-081) + preset alerts
    evaluation.py        8-case evaluation + 20-incident "learning curve"
  seed_memory.py         Loads seeds into Hindsight with stable document IDs
  tests/                 test_workflow, test_groq, test_local_memory, test_learning_upgrades, demo_server, conftest
frontend/src/
  main.tsx               App shell + Investigation view
  api.ts                 Typed fetch client
  AlertStream.tsx        Live/novel alert stream UI
  Review.tsx             Approve/save resolution
  MemoryKnowledge.tsx    Review queue + mental models
  Learning.tsx           Guided "replay same alert" demo
  Scoreboard.tsx         Evaluation + 20-incident curve chart
  Report.tsx             Baseline vs memory cards
docs/  PRD, ARCHITECTURE, API, DATA_MODEL, EVALUATION, DEMO_SCRIPT, OPEN_QUESTIONS
local_memory.sh / .ps1   Start local Hindsight
docker-compose.yml, Dockerfile.backend, Dockerfile.frontend
.local/                  review_queue.json, mental_models.json cache, test screenshots
```

---

## 4. How a request flows (`POST /api/analyze`)

1. Request body `Analysis {alert, logs, mode: "both"|"baseline"}` validated (alert 3–140 chars, logs 4–1500 chars, extra fields forbidden).
2. `service.compare()`:
   1. **Baseline**: `diagnose(alert)` with `records=None` → generic candidates → `GroqTriage.rank()`.
   2. If `mode == "both"`: `memory.recall(alert + "\n" + logs)` from Hindsight.
   3. `diagnose(alert, records)` → memory-informed candidates → `GroqTriage.rank()`.
   4. If memory result has evidence and is not escalated: call Hindsight `reflect` and attach `reflect_summary`.
3. Returns `{baseline: Result, memory: Result | null, error: str | null}`.

### 4.1 `diagnose()` — the real decision engine (service.py)
- Tokenizes alert+logs: lowercase words ≥3 chars (`[a-z_]{3,}`) plus literal `429`/`503`, minus stopwords (`error, warn, info, payment, service, http, post, missing, unknown`).
- Three hard-coded **families** matched by keyword sets:
  - DB pool: `pool, db_pool, acquire, connections, leases`
  - Rate limit: `429, quota, throttled, throttling`
  - Webhook queue: `webhook, consumer, partition, backlog`
- Exactly one family matched → generic causes + family check. Recalled record counts as evidence if it shares a family signal **and** ≥2 terms with the alert.
- No family matched and logs have ≥3 terms → evidence only if a **reviewed** record has **exactly identical** alert and logs strings.
- More than one family matched → no causes → escalate.
- Evidence sorted (reviewed first, newest first); causes ranked by vote count of `root_cause`; >1 distinct cause → conflict → escalate.
- Escalate if: no causes, conflict, or memory mode with zero evidence.
- `uncertainty` is just `"High"` or `"Moderate"` (no calibration).

### 4.2 Groq's role (groq_adapter.py)
- Groq does **not** invent causes. It receives the candidate list from `diagnose()` and returns: ranking of candidate IDs, 2 distinct read-only checks chosen from a list, a verbatim log substring, optional escalate flag.
- Server validates every index and that the log signal appears verbatim; any invalid reply → fallback to rules result.
- 10 s HTTP timeout, 12 s deadline, no retry. 401/403/404/429 or 2 other failures disables Groq for the rest of that run.
- Engine label on each card: `groq`, `fallback` (rules), or `safety` (escalated before calling Groq).

### 4.3 Memory (hindsight_adapter.py)
- `retain`: one document per incident, `document_id = incident_id`, tag `pagermind-v1`, full `Incident` JSON stored in metadata, synchronous (`retain_async=False`), 90 s timeout, must confirm `items_count == 1`.
- `recall`: types `world`+`experience`, tag strict, 4096 tokens, 15 s timeout. Each fact's metadata is re-validated as `Incident` and must match its `document_id`; unverifiable results → error.
- `configure_bank`: mission, disposition (skepticism 4, literalism 5, empathy 2), 3 directives (no auto-remediation, cite INC IDs, surface failed fixes).
- `reflect` + native mental models: only work if the Hindsight server has an LLM configured; otherwise silently return `None`/`[]`.
- New client per operation (opened and closed each call).

### 4.4 Learning loop
- Path A (`POST /api/resolutions`): human submits `approved: true` resolution → ID = `INC-` + first 10 hex of SHA-256 of the payload → retained → mental models refreshed.
- Path B (`POST /api/incidents/resolve` → review queue): auto post-mortem draft (Groq or rules) stored in `.local/review_queue.json` → `/api/memory/{id}/approve` (optionally edited) retains it; `/reject` discards.

---

## 5. API endpoints (main.py)

| Method | Path | Purpose |
|---|---|---|
| GET | /api/alerts | Preset alerts |
| GET | /api/health | Hindsight status (does a real recall each call) |
| POST | /api/analyze | Baseline vs memory comparison |
| POST | /api/resolutions | Approve + retain resolution |
| POST | /api/incidents/resolve | Create post-mortem draft |
| GET | /api/memory/pending | Review queue |
| POST | /api/memory/{id}/approve | Retain draft (with edits) |
| POST | /api/memory/{id}/reject | Reject draft |
| GET | /api/memory/models | Mental models (recomputes each GET) |
| POST | /api/memory/reflect | Configure bank + refresh models |
| GET | /api/evaluation | 8-case evaluation against live bank |
| GET | /api/evaluation/learning-curve | 20-incident simulated curve |
| POST | /api/stream/emit | Emit one synthetic alert |
| GET | /api/stream/alerts | SSE stream (interval 0.5–30 s, 1–100 events, every 4th novel) |

No authentication. Intended for loopback only.

---

## 6. Evaluation results (as documented + re-run today)

**8-case evaluation (docs/EVALUATION.md, 2026-12-16):** exact first cause on repeat alerts baseline 0/6 vs memory 6/6; evidence citation 0/6 vs 6/6; escalation correct 8/8 both. Live Groq run was "mixed" (hit 429 mid-run).

**20-incident learning curve (re-run 2026-12-17):**
- ~~Baseline final accuracy 0.0%, memory 75.0%, "MTTR reduction" 42.9%.~~ *(fixed on demo-prep)*
- Memory is wrong on first sight of each family (steps 1–4, 9) and correct on every repeat after.

---

## 7. Weaknesses, bugs and risks  **[Assessment]**

### 7.1 Credibility of the results (most important for judging)
1. ~~**The learning curve is not measured, it is computed from constants.** `evaluate_learning_curve()` calls `diagnose()` directly against an in-memory Python list — **no Hindsight, no Groq**. MTTR values are hard-coded (32 / 24 / 10.5 / 8 minutes). The "42.9% MTTR reduction" is therefore a property of those constants, not of the system. PRD lists "real MTTR claims" as a non-goal; the UI must label this very clearly or a judge may call it misleading.~~ *(fixed on demo-prep)*
2. **Baseline can never score.** Baseline returns generic family labels ("Database connection pool saturation") while the expected answers are the specific seed labels, so baseline = 0% by construction. Docs admit this ("favors memory by design"). A fairer comparison: score at the family level too, or give the baseline a plain RAG/keyword search over the same incidents.
3. **"Learning" is mostly keyword rules.** Three hard-coded families + an exact-string match for anything else. Hindsight's semantic recall is used, but `diagnose()` then filters by keyword overlap, so a paraphrased alert outside the three families will never match. The LLM only reorders.
4. Small, self-similar dataset (4 seeds, 8 cases, vocabulary overlaps fixtures).

### 7.2 Correctness / logic
5. ~~**Family collision:** the "Webhook TLS handshake failed" scenario contains `webhook`, so it is classified into the *webhook-queue* family and gets queue checks ("consumer lag by partition") on first sight, which is wrong for a TLS cert problem.~~ *(fixed on demo-prep)*
6. ~~Any alert mentioning two families (e.g. a pool timeout causing 429s) always escalates with no hypotheses at all — even when memory has an exact past match.~~ *(fixed on demo-prep)*
7. ~~`terms()` drops all numbers except 429/503, so codes like `CERT_EXPIRED` survive but `500`, `502`, `504` vanish.~~ *(fixed on demo-prep)*
8. ~~Conflict = any two different `root_cause` strings, even trivial wording differences of the same cause → spurious escalation as the bank grows. Needs normalization/clustering of causes.~~ *(fixed on demo-prep)*
9. ~~Exact-match rule for novel incidents is brittle: different timestamps in logs (the simulator inserts `{ts}`) break the match. The learning curve hides this because it reuses identical strings.~~ *(fixed on demo-prep)*
10. `uncertainty` is a two-value label, not calibrated.

### 7.3 Code quality
11. ~~Duplicate ID-hashing logic in `/api/resolutions` and `_incident_from_fields()`.~~ *(fixed on demo-prep)*
12. ~~Several `except Exception: pass` / `return None` blocks (mental model refresh, reflect, configure_bank) swallow errors silently — hard to debug in a live demo.~~ *(fixed on demo-prep)*
13. ~~`GET /api/memory/models` and `/api/health` do heavy work (recall / reflect / refresh) on every GET; UI polling will hammer Hindsight and possibly Groq.~~ *(fixed on demo-prep)*
14. ~~`reflect` runs inline inside `/api/analyze`, adding up to 15 s latency to the comparison.~~ *(fixed on demo-prep)*
15. ~~`ReviewQueue` is a JSON file with read-modify-write, no file locking → races if two requests approve at once.~~ *(fixed on demo-prep)*
16. ~~Module-level `itertools.cycle` state in simulator is shared across all clients.~~ *(fixed on demo-prep)*
17. ~~New Hindsight client per call (connection overhead).~~ *(fixed on demo-prep)*

### 7.4 Docs / repo hygiene
18. ~~**Large uncommitted work:** 14 modified files (+1,208 lines) and 10 untracked files (postmortem, mental_models, simulator, AlertStream, MemoryKnowledge, Docker files, new tests). Only one commit exists. Risk of losing work; commit before more changes.~~ *(fixed on demo-prep)*
19. ~~Docs are stale: ARCHITECTURE.md says "without training or Hindsight Reflect" and PRD mentions only the 8-case eval, but code now uses Reflect, mental models, post-mortems, SSE and the 20-incident curve.~~ *(fixed on demo-prep)*
20. README install steps are Windows-first; Linux is a footnote.
21. ~~Band AI integration absent;~~ (Resolved: Band Desktop is a development tool, see [BAND.md](BAND.md).) Content guide missing.

### 7.5 Security (acceptable for a demo, note for judges)
22. No auth, no CORS policy, no rate limits; relies on loopback. Groq key only server-side (good). Prompt-injection is mitigated because Groq can only pick from server-provided indices and the log signal must be verbatim (good design).

---

## 8. Strengths  **[Assessment]**
- Very clear safety story: LLM can't invent causes or actions, fail-closed validation, human approval gate, escalation on ambiguity.
- Honest docs about limitations.
- Works fully offline (rules fallback) — demo can't be killed by Groq rate limits.
- Evidence is traceable to specific incident IDs; failed fixes are surfaced.
- Good test coverage of the core paths (37 tests passing).

---

## 9. Suggested improvements (prioritized)  **[Assessment]**

**P0 — before demo**
1. ~~Commit current work (`git add` untracked files too).~~ *(fixed on demo-prep)*
2. ~~Label the 20-incident curve "simulated with fixed MTTR assumptions" in UI, or better: run it through the real `compare()` with a fresh Hindsight bank.~~ *(fixed on demo-prep)*
3. Add a fair baseline (keyword/vector search over the same incidents without Hindsight) so the comparison is memory-system vs memory-system, not memory vs nothing.
4. ~~Fix family collision (TLS → webhook): use word-boundary weighted scoring or let the model choose the family.~~ *(fixed on demo-prep)*
5. Update ARCHITECTURE.md / PRD to match current features.

**P1 — quality**
6. ~~Replace exact-string match for novel incidents with Hindsight similarity score threshold + normalized logs (strip timestamps/IDs).~~ *(fixed on demo-prep)*
7. Normalize / cluster root causes before conflict detection.
8. Cache `/api/health` and `/api/memory/models`; move reflect to an async/background call or a separate button.
9. Log swallowed exceptions; surface them in a debug panel.
10. Deduplicate ID hashing; lock or move the review queue into Hindsight/SQLite.
11. Allow multi-family alerts with ranked families instead of instant escalation.

**P2 — wow factor**
12. Let Groq propose new hypotheses for novel alerts (clearly marked "unverified") while keeping the read-only/approval guardrails.
13. Show a "memory diff" panel: what new fact changed the answer.
14. ~~Decide and implement Band AI role (e.g. as the on-call chat surface that calls `/api/analyze`).~~ Resolved: Band Desktop is a development tool, see [BAND.md](BAND.md).

---

## 10. Questions to ask the reviewing AI
- Is the safety architecture (LLM only ranks server-provided choices) too restrictive for a "learning" demo? How to loosen it safely?
- How should the evaluation be redesigned so judges trust the numbers?
- What's the minimal change to make recall semantic rather than keyword-gated?
- ~~How should Band AI plausibly fit in?~~ Resolved: Band Desktop is a development tool, see [BAND.md](BAND.md).
