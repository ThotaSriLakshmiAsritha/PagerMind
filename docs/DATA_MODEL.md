# Data model

## Synthetic incident

Each incident is one Hindsight document tagged `pagermind-v1`. Its human-readable content describes symptoms, failed attempts, cause and resolution. Metadata key `incident` holds the validated JSON source record. Only documents matching the returned document ID qualify as evidence.

| Field | Meaning |
|---|---|
| incident_id | Stable seed ID or INC- plus ten uppercase SHA-256 hex characters from the review |
| service | Fixed payment-service |
| alert, logs | Symptom title (3–140 characters) and log excerpt (4–1500) |
| root_cause | Reviewer-confirmed fictional cause, 3–140 characters |
| failed_fix | Optional unsuccessful attempt and its effect, 4–500 characters |
| resolution | Successful attempt and outcome narrative, 4–500 characters |
| outcome | resolved |
| source, date | seed or review, ISO calendar date |
| approved | Required boolean on review requests only. False prevents retention. |

Preset severity is a UI hint. INC-104 and INC-097 describe settlement-related connection exhaustion. INC-088 covers gateway retries. INC-081 covers a webhook partition.

## Evaluation

Each case has a unique alert title, logs, expected cause or null, and acceptable evidence IDs. A null cause expects escalation. Each mode records the engine, model, fallback reason, top cause, cited IDs, escalation, exact correctness, evidence hit and routing correctness. Unscored fields are null. Metrics are integer passed/total pairs.

## Fields added on demo-prep

- **Incident**: `cause_key` (optional, `^[a-z0-9_]{3,60}$`, groups reworded causes), `supersedes` (optional `INC-…`, retires an older record), `cause_signature` (list of log patterns that confirmed the cause; a pattern matches when all its words appear in one normalized log line), `similarity` (set from Hindsight's cosine at recall time, never stored).
- **Resolution / approval edits**: optional `cause_key`, `supersedes` and `cause_signature` (omitted: the suggestion from `/api/signature/suggest`; `[]`: no signature, so the record can never confirm a match).
- **Result**: `evidence_tier`, `confirmed_by` (the signature pattern found in the current logs), `instruction_lines` (instruction-like log lines, shown as a badge, never change the decision), `families`, `failed_fix_warnings`, `warnings`, `unverified_hypotheses`.
- **Incident IDs**: `INC-` plus the first 10 hex characters of SHA-256 over the normalized alert, normalized logs, and cause key (or root cause). The same failure re-approved with different notes keeps one ID.
