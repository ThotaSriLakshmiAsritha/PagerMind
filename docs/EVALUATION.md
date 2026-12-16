# Simulated evaluation

Open Evaluation and click Run 8 cases. The endpoint uses the same comparison code as Investigation, with one Groq adapter per run. Both eligible passes use `openai/gpt-oss-120b`, the same prompt, strict schema, temperature zero and low reasoning effort. Only the second pass receives validated Hindsight results and memory-derived choices. Neither pass receives the answer key. Each run uses the current bank. Reproduce the seed-only scores in a fresh bank.

## Rules fallback with live local Hindsight

The key-disabled verification produced six rules fallbacks and two safety escalations per mode. Mock transport tests verify request isolation and response handling only.

| Measured on the four local seeds | Baseline | Hindsight |
|---|---:|---:|
| Exact first cause on repeat alerts | 0/6 | 6/6 |
| At least one expected incident ID | 0/6 | 6/6 |
| Correct escalation decision | 8/8 | 8/8 |

These are simulated measurements from /api/evaluation on 2026-12-16. The first two scores favor memory by design. The baseline can name the general failure family but cannot cite records or use their specific cause labels. The evidence score measures retrieval and filtering. The model can reorder available choices but cannot add a label or record. These numbers do not establish superiority over another retrieval system, reliability on real logs, or any MTTR effect. Sample size is small and vocabulary overlaps the fixtures.

## Measuring Groq

The 2026-12-16 live run used Groq GPT-OSS 120B and the four local Hindsight seeds. The checkout preset returned pool saturation on the baseline side and idle connections held by the settlement worker on the memory side, supported by INC-104 and INC-097.

The first eight-case evaluation was **mixed**. Groq returned nine accepted decisions before HTTP 429. The memory side of Queue backlog and both sides of Delivery timeout used rules fallback. Both ambiguous cases went directly to safety escalation in each mode. On the four fully paired Groq cases, the baseline matched 0/4 exact historical labels and Hindsight matched 4/4. Both modes made the expected escalation decision on all eight cases across the combined workflow. The same label and evidence limitations described above apply.

A separate retry through /api/analyze for Queue backlog and Delivery timeout returned four accepted Groq decisions. The baseline matched 0/2 exact causes and the memory side matched 2/2, both citing INC-081. Combining the first four complete pairs with these two new pairs gives 0/6 baseline and 6/6 Hindsight exact matches across two batches. This excludes all fallback rows and the original unpaired Queue backlog baseline.

Configure the backend key locally and restart FastAPI before running the same set. The current four-seed bank normally yields 12 eligible calls and four safety decisions across the two modes. Inspect the engine counts and each case before reporting. A fallback contributes to the overall workflow score. If any eligible side falls back, label the run mixed and avoid attributing its aggregate to Groq. For a paired model comparison count only repeat cases with engine groq on both sides, include that denominator and report safety decisions separately. Identical settings do not guarantee identical rankings.

## Test cases

| Alerts | Expected evidence | Decision |
|---|---|---|
| Checkout delayed, Worker timeout | INC-104 or INC-097 | Check idle settlement connections |
| Gateway failures, Payment throttled | INC-088 | Investigate retry limits |
| Queue backlog, Delivery timeout | INC-081 | Check webhook partition consumer |
| Payment anomaly | None | Escalate missing signal |
| Mixed symptoms | None | Escalate ambiguous signal |

A failed recall suppresses the full memory score. The baseline remains available. Routing matches the expected escalation boolean on all eight cases. Exact first-cause and evidence metrics exclude both ambiguous cases.

## Separate learning check

The opt-in local test creates a new bank with one unrelated incident. A receipt renderer alert escalates. It records an approved fictional font resolution, opens another client and verifies the new ID, changed top hypothesis and unchanged baseline. This checks persistent reuse independently of the seeded comparison. Unit tests also cover false or malformed approval, unavailable memory, conflicting records, empty recall and validation.
