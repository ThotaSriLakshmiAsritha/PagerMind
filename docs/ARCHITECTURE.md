# Architecture

```mermaid
flowchart LR
  UI[React + TypeScript] -->|Vite proxy| API[FastAPI]
  API -->|Validated alert| P[Shared diagnostic rules]
  API -->|Recall or approved retain| A[Hindsight adapter]
  A -->|Python SDK| H[Hindsight API]
  H --> D[(Named pg0 database)]
  H --> M[MiniLM ONNX embeddings]
  A -->|Validated evidence| P
  P -->|Eligible candidates and checks| G[Groq adapter]
  G -->|Stateless JSON schema request| L[Groq GPT-OSS 120B]
  L -->|Ranked IDs and log signal| V[Validate against request]
  V --> API
  P -->|Safety escalation or fallback| API
  S[Seed CLI] --> A
  API --> E[Eight-case evaluation]
  E --> P
  E --> A
```

## Flow

1. React fetches presets and bank status independently. The first preset is selected. Generation begins on Run comparison. Editing clears stale results. FastAPI validates the alert and log excerpt once.
2. The baseline calls the diagnostic policy with no records. In both mode the adapter also calls Hindsight with the same alert and logs. The query excludes evaluator answers. Recall is scoped to the configured bank, strict demo tag and world/experience records.
3. **Which score the gate uses.** The gate reads `RecallResult.scores.semantic` from Hindsight 1.3.2. Hindsight computes it in its semantic retrieval arm as the pgvector cosine similarity `1 - (embedding <=> query_embedding)` (`hindsight_api/engine/memories/pg/recall.py`, semantic arm). It copies that raw value into `ArmScores.semantic` before reciprocal-rank fusion (`engine/search/fusion.py`), so it is a plain cosine and not the fused `final` or reranker score. Both embeddings use all-MiniLM-L6-v2 (ONNX). The query is the normalized alert and logs. The stored side is the incident narrative PagerMind retains (alert, normalized symptoms, cause, failed attempt and resolution), chunked by Hindsight. When a document has several chunks, the adapter keeps the highest cosine. If a document surfaced only through BM25, graph or temporal retrieval, `semantic` is null. The gate then falls back to the offline keyword rule. The cosine of a given pair does not change as the bank grows. Only whether a document makes the semantic arm's candidate pool can change.
4. Logs are normalized first (`text.py`: timestamps, UUIDs, IPs and request IDs removed). The adapter validates stored JSON metadata against the incident schema, checks each document ID, and keeps Hindsight's per-result `scores.semantic`. A record counts as evidence when similarity is at least 0.70, or at least 0.50 with no contradicting keyword family. Keyword families (DB pool, rate limit, webhook queue, TLS) use strong failure-mode words. Component nouns such as "webhook" never classify on their own. Without a score (offline), a shared family signal plus two shared terms is required.
5. Causes are grouped by `cause_key` (chosen at approval, or derived from the cause text) and weighted by source and recency. A runner-up with half the leader's weight is a conflict. A record named in another record's `supersedes` is ignored. Alerts that span several families escalate unless the evidence explains every family with one cause. Conflicts, novel alerts and memory passes without evidence escalate before inference. **Cause-signature gate:** the records behind the top cause must have a `cause_signature` pattern in the current logs (all words in one normalized line). Otherwise the result is `unconfirmed` ("Similar past incident: not confirmed"): the past cause stays as a candidate, the first step is the check that would confirm it, and it escalates. Similar symptoms are not the same cause. Other cases go to Groq. Each result carries an `evidence_tier` (verified repeat, similar precedent, unconfirmed, novel, conflict) and any recorded failed fixes as `failed_fix_warnings`.
6. The reviewer confirms a fictional resolution. The server checks approval and awaits Hindsight retention. Run again to recall the new document. Repeated requests with the same content reuse one ID. The app has no local history fallback.

## Groq decision boundary

`groq_adapter.py` calls [Chat Completions](https://console.groq.com/docs/api-reference) with `openai/gpt-oss-120b`, low reasoning effort, temperature zero and a strict schema generated from the same Decision class in both modes. Each request has a fresh message list. Baseline receives the alert, logs, generic choices and an empty evidence array. Only after that step does comparison recall matching records. A baseline-only API call returns before any recall. The UI's separate health call reads bank status independently.

The model ranks all candidate IDs, selects two distinct read-only checks, extracts a short log substring and can request escalation. The server validates every index and the verbatim signal, then assembles display text from trusted choices. It owns the evidence list, warnings, uncertainty, escalation floor and approval flag. Unexpected tools, incomplete responses and invalid selections fail closed. No tool definitions or execution loop exist.

Each request has a 10-second HTTP timeout and 12-second overall deadline, with no automatic retry. HTTP 401, 403 or 404 stops Groq until restart. HTTP 429 pauses it for the `retry-after` period (capped at 60 s). Two other failures in one run pause it for 15 s. Identical requests are answered from an in-process cache, because temperature is zero. Only failure categories or status codes reach the client. No provider error body or key is returned. The next comparison or evaluation gets its own failure counter.

## Guesses for novel alerts

When the memory side escalates as **novel** (no evidence) and Groq is available, `GroqTriage.guess` asks for up to two candidate causes. Each guess must quote one complete log line verbatim and pick a check from a fixed read-only list (`GUESS_CHECKS`). Any invalid, ungrounded or unsafe guess rejects the whole reply, and the card gets a warning instead. Guesses are shown separately as **UNVERIFIED** and never change `escalation`.

A second wall, `MUTATING`, rejects any ranked check or guess that contains restart, rollback, delete, drop, truncate, scale, kill, drain, cordon, apply, patch, update, insert, set, exec or rm (whole words, case-insensitive). The ranking then falls back to rules. Guesses that cite an injection-looking line ("ignore previous instructions", kubectl, sudo, rm -rf) are rejected.

## Memory diff

`service.memory_diff(before, after)` is a pure function of two `Result`s, served at `POST /api/memory/diff`.

> **Optional / experimental, not part of the main flow:** `band_adapter.py` can post comparisons into a Band room and turn a human `approve <token> fix: …` message into the normal `resolve()` call. Off unless `BAND_ENABLED=true`, tested only against a mock, never run against a real workspace. Our Band requirement is met with Band Desktop as a development tool (BAND.md section A).

## Boundaries

- `backend/app/main.py` handles endpoints and approval. `models.py` validates contracts. `service.py` ranks causes and selects safe checks. `evaluation.py` scores observations. `synthetic_data.py` supplies alerts and seeds. Only `backend/seed_memory.py` loads seeds into the bank.
- `hindsight_adapter.py` owns [SDK calls](https://hindsight.ai/oss/sdks/python), timeouts and errors. A fresh client closes after each operation. No SDK credentials reach React.
- The local launcher uses [Hindsight chunk extraction](https://hindsight.ai/oss/developer/configuration) on complete incident narratives, with neural embeddings and rank fusion. Learning comes from persistent retrieval of approved outcomes. Groq ranks the current choices without training. Hindsight Reflect runs only through `POST /api/analyze/reflect`, which the UI calls after the cards render, and only works when the Hindsight server has an LLM configured. Health and mental-model reads are cached (10 s and 60 s) and refreshed after every approval. One Hindsight client is shared per event loop.
- One local user and synthetic inputs only. Vite proxies /api to FastAPI over loopback. Hindsight owns persistent storage. When enabled, Groq is the external inference service. A browser reload clears transient form state. There is no production integration, external deployment or Band AI integration.
