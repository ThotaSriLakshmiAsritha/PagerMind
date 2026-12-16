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

## GET /api/evaluation

Returns simulated, cases, error and both mode summaries. Example of one summary follows.

```json
{"correct":{"passed":6,"total":6},"hit":{"passed":6,"total":6},"routing":{"passed":8,"total":8}}
```

Each case contains alert, expected, baseline and optionally memory. Each measurement includes engine, model and fallback_reason. Aggregates include all returned engines. A failed recall makes the aggregate memory null and removes partial memory rows. This endpoint can incur Groq usage. See [metrics](EVALUATION.md).
