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
3. The adapter validates stored JSON metadata against the incident schema, checks each document ID and deduplicates facts. The policy filters by shared diagnostic signals and at least two shared terms. Outside the three known families, only an exact reviewed recurrence with at least three meaningful log tokens qualifies. Mixed families escalate.
4. The most frequent reviewed causes lead the initial ordering. Missing signals, conflicting causes, mixed symptoms and a memory pass without corroboration trigger human review before inference. Other cases go to Groq. Uncertainty labels express evidence strength and have no probability calibration.
5. The reviewer confirms a fictional resolution. The server checks approval and awaits Hindsight retention. Run again to recall the new document. Repeated requests with the same content reuse one ID. The app has no local history fallback.

## Groq decision boundary

`groq_adapter.py` calls [Chat Completions](https://console.groq.com/docs/api-reference) with `openai/gpt-oss-120b`, low reasoning effort, temperature zero and a strict schema generated from the same Decision class in both modes. Each request has a fresh message list. Baseline receives the alert, logs, generic choices and an empty evidence array. Only after that step does comparison recall matching records. A baseline-only API call returns before any recall. The UI's separate health call reads bank status independently.

The model ranks all candidate IDs, selects two distinct read-only checks, extracts a short log substring and can request escalation. The server validates every index and the verbatim signal, then assembles display text from trusted choices. It owns the evidence list, warnings, uncertainty, escalation floor and approval flag. Unexpected tools, incomplete responses and invalid selections fail closed. No tool definitions or execution loop exist.

Each request has a 10-second HTTP timeout and 12-second overall deadline, with no automatic retry. HTTP 401, 403, 404 or 429 pauses Groq for the rest of the current run. Two other failures have the same effect. Only failure categories or status codes reach the client. No provider error body or key is returned. The next comparison or evaluation gets its own failure counter.

## Boundaries

- `backend/app/main.py` handles endpoints and approval. `models.py` validates contracts. `service.py` ranks causes and selects safe checks. `evaluation.py` scores observations. `synthetic_data.py` supplies alerts and seeds. Only `backend/seed_memory.py` loads seeds into the bank.
- `hindsight_adapter.py` owns [SDK calls](https://hindsight.ai/oss/sdks/python), timeouts and errors. A fresh client closes after each operation. No SDK credentials reach React.
- The local launcher uses [Hindsight chunk extraction](https://hindsight.ai/oss/developer/configuration) on complete incident narratives, with neural embeddings and rank fusion. Learning comes from persistent retrieval of approved outcomes. Groq ranks the current choices without training or Hindsight Reflect.
- One local user and synthetic inputs only. Vite proxies /api to FastAPI over loopback. Hindsight owns persistent storage. When enabled, Groq is the external inference service. A browser reload clears transient form state. There is no production integration, external deployment or Band AI integration.
