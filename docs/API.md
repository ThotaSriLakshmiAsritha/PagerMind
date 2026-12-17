# PagerMind HTTP API

Use http://127.0.0.1:8000 or the same-origin Vite proxy. Send JSON. Interactive request schemas are at /docs. Validation failures return 422.

## GET /api/alerts

Returns an array of presets. A shortened example follows.

```json
[{"alert":"Checkout latency spike","logs":"db_pool acquire timeout active 50/50","severity":"SEV-1"}]
```

## GET /api/health

Performs a tagged bank recall. The records are the results within the recall budget. A provider failure returns HTTP 200 with available false, empty records and a safe error message.

```json
{"available":true,"bank_id":"pagermind-payment-service","records":[]}
```

## POST /api/analyze

Only alert, logs and optional mode are accepted. Mode defaults to both. Use baseline to avoid a memory call. Send synthetic data only. A configured server sends eligible alerts to Groq, with matched records only on the Hindsight pass.

Both response cards expose the same fields. The data source is `mode` (baseline or hindsight). The decision source is `engine`.

| engine | model | fallback_reason | log_signal |
|---|---|---|---|
| groq | openai/gpt-oss-120b | null | Verified excerpt of the input logs |
| fallback | null | Safe explanation such as Groq key missing | null |
| safety | null | null | null |

Safety means deterministic escalation prevented an inference call. Groq may also escalate a case. Approval always remains required. Internally, both modes request the same strict JSON fields from Groq, for example `{"hypothesis_order":[1,0],"check_ids":[2,0],"log_signal":"db_pool full","escalate":false}`. IDs are zero-based indexes into server-supplied options. The API returns resolved text.

```json
{"alert":"Payment anomaly","logs":"trace missing","mode":"both"}
```

Example of a successful recall without corroboration follows. For supported cases evidence contains full [incident records](DATA_MODEL.md). Hypotheses are ordered strongest first.

```json
{
  "baseline":{"mode":"baseline","engine":"safety","model":null,"fallback_reason":null,"log_signal":null,"hypotheses":[],"next_steps":["Request a fresh trace and service metrics.","Escalate to the payment service owner."],"uncertainty":"High","escalation":true,"approval_required":true,"evidence":[]},
  "memory":{"mode":"hindsight","engine":"safety","model":null,"fallback_reason":null,"log_signal":null,"hypotheses":[],"next_steps":["Request a fresh trace and service metrics.","Escalate to the payment service owner."],"uncertainty":"High","escalation":true,"approval_required":true,"evidence":[]},
  "error":null
}
```

If recall fails, memory is null and error is a string. A baseline-only call returns null for both fields.

## POST /api/resolutions

```json
{"alert":"Receipts delayed","logs":"receipt renderer waiting font cache","root_cause":"Missing receipt font","resolution":"Restored the synthetic font bundle.","approved":true}
```

Success returns the generated document ID, for example `{"retained":true,"incident_id":"INC-A123456789"}`. An optional failed_fix records an unsuccessful attempt. Approval must be a JSON boolean. False returns 403. A provider error returns 503. After a timeout, check the bank before retrying the same payload.

## POST /api/analyze — new result fields

Each result also has `evidence_tier` (`generic`, `verified_repeat`, `similar_precedent`, `unconfirmed`, `novel`, `conflict`), `confirmed_by`, `instruction_lines`, `families`, `failed_fix_warnings` (one line per recorded failed fix) and `warnings`. Evidence records carry `similarity` (Hindsight semantic score) when recalled live. The query sent to Hindsight is the normalized alert and logs. Reflect is no longer called inline.

## POST /api/analyze/reflect

Body: `{alert, logs}`. Returns `{reflect_summary, warning}`. Only produces text when the Hindsight server has an LLM configured. The UI calls it after the cards render.

## POST /api/resolutions — optional fields

`cause_key` (`^[a-z0-9_]{3,60}$`) groups reworded causes for conflict detection. `supersedes` (`INC-…`) retires an older record. IDs come from the normalized alert, logs and cause, so re-approving the same failure with different notes keeps one ID. `cause_signature` (up to 5 patterns, 3–80 characters) is the log evidence that confirmed the cause; omit it to use the suggestion. The same fields are accepted as edits on `POST /api/memory/{id}/approve`.

`POST /api/signature/suggest` with `{root_cause, logs}` returns `{cause_signature: [...]}`: the root-cause words that co-occur in one log line, minus pure symptom words. The review form prefills it.

## GET /api/evaluation

Creates a fresh `pm-eval-*` bank, seeds it, runs 24 cases through three systems and deletes the bank. Returns `bank_id`, `error`, `kinds`, `cases` (each with `no_memory`, `keyword_rag`, `hindsight` measurements: top, outcome, tier, evidence, engine, ms) and `systems` (per system: `top_cause`, `recall_at_3`, `family`, `right_cause_first`, `confident_wrong` as `{passed,total,ci95}`, `outcomes` (counts per bucket: `confirmed_correct`, `escalated_right_surfaced`, `correctly_escalated`, `escalated_not_surfaced`, `confident_wrong`, and `total`; they sum to the set size), plus `latency_ms`). `set` is `main`, `heldout`, `lookalikes_v2` or `heldout_v3`; `label` is `"after confirmation fix (not blind)"` for `heldout` and the freshest-set label for `heldout_v3` (the name of the saved run `eval/runs/heldout-after-fix-2026-12-17.json`), otherwise null. Rules-only unless `groq=true` (one run spends a large share of the free tier's 100 requests a day). Each system also reports `engines` (groq / fallback / safety counts); the response has `denominators` explaining each metric's total. `systems` is null if Hindsight fails. See [metrics](EVALUATION.md).

## GET /api/evaluation/learning-curve

Replays 20 incidents through a fresh `pm-curve-*` bank. Returns `systems` (correct, abstained_correctly, abstained, confident_wrong, final_accuracy) and per-step outcomes. No time-to-resolve figures.

## POST /api/memory/diff

Body: `{before: Result, after: Result}`, usually the memory result before an approval and after the replay. Returns `changed`, `previous_top`, `new_top`, previous/new escalation and tier, `new_evidence` (each with incident_id, root_cause, similarity, reviewed, failed_fix), `dropped_evidence` and a one-sentence `explanation`.

## Result field `unverified_hypotheses`

On novel memory results only, when Groq is available: up to two `{hypothesis, log_line, check, model}`. `log_line` is a verbatim line from the submitted logs. These never change `escalation`.

## POST /api/band/triage and POST /api/band/inbound (experimental, optional)

Not the Band deliverable and never run against a real workspace; see BAND.md section B.


Both return 404 unless `BAND_ENABLED=true`. Triage body: `{chat_id, handle, alert, logs}`. It returns `{token, message_id, memory_error}`. Inbound body: `{chat_id, message: {content, sender_type, ...}}` with header `X-PagerMind-Secret`. See [BAND.md](BAND.md).
