# Evaluation

All numbers below come from runs on 2026-12-17. `python3 eval/render_tables.py` prints every table from the committed run files against local Hindsight 1.3.2 in rules mode (no Groq key configured, so every eligible answer is the rules ranking). The raw output of each run is committed in `eval/runs/`. Intervals are 95% Wilson intervals.

Reproduce (with Hindsight running on :8888):

```bash
.venv/bin/python -m backend.run_eval main      # eval/runs/main-2026-12-17.json
.venv/bin/python -m backend.run_eval heldout   # eval/runs/heldout-2026-12-17.json
.venv/bin/python -m backend.run_eval curve     # eval/runs/curve-2026-12-17.json
```

Or use **Evaluation** in the UI, or `GET /api/evaluation?set=main|heldout` and `GET /api/evaluation/learning-curve`.

Every run creates a fresh Hindsight bank (`pm-eval-*` / `pm-curve-*`), loads the same approved incidents (`backend/app/eval_dataset.py`: four seeds, a TLS incident and two conflicting refund incidents), and deletes the bank afterwards. The live demo bank is never read.

## Three systems, one variable

| System | Retriever | Everything else |
|---|---|---|
| No memory | none | same policy, same Groq ranking, same safety rules |
| Keyword RAG | BM25 over the same incidents, offline keyword rule | same |
| Hindsight | Hindsight recall, gate on its raw cosine (`scores.semantic`) | same |

No system sees the expected answers.

Latency `0.0 ms` means under 0.05 ms: in rules mode those systems make no network call.

**Metrics.** Exact cause: the top hypothesis is the approved cause and the case was not escalated. Recall@3: an expected incident ID is in the first three evidence records. Family: the first failure family is right, which lets the no-memory baseline get credit for a correct generic answer. Escalation: escalated exactly when the right answer is to escalate. Confidently wrong: not escalated and wrong. This is the safety metric.

## 1. Main set (24 cases): thresholds were tuned on this set

6 repeats, 6 paraphrases, 2 cascades, 2 decoys, 2 conflicts, 5 novel, 1 prompt injection. The similarity thresholds (0.70 / 0.50) were chosen by looking at scores on this bank and this kind of alert, so **this table flatters Hindsight**.

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Exact cause (cases with a known answer) | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right past incident in top 3 | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right failure family | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right escalation call | 22/24 (95% CI 74–98%) | 22/24 (95% CI 74–98%) | 22/24 (95% CI 74–98%) |
| Confidently wrong (lower is better) | 13/24 (95% CI 35–72%) | 0/24 (95% CI 0–14%) | 0/24 (95% CI 0–14%) |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 20.5 / 25.0 ms |

**Why the denominators differ** (generated from the run file):
- Exact cause (cases with a known answer): 15/24: counted only on cases with one approved cause. Excluded 9 whose right answer is to escalate: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right past incident in top 3: 15/24: counted only on cases with a known past incident to find. Excluded 9: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right failure family: 15/24: counted only on cases that belong to one of the four failure families. Excluded 9 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right escalation call: 24/24: every case counts.
- Confidently wrong (lower is better): 24/24: every case counts.

## 2. Held-out set (16 cases): the unbiased number

`eval/heldout.json` was written and committed (commit 7bf3720) before it was run, and it was run exactly once with unchanged thresholds (`eval/runs/heldout-2026-12-17.json`). Afterwards, a unit test for the memory-diff feature exposed an unrelated classifier bug: "stalled" counted as a strong queue signal, so "receipt export stalled" looked like a queue problem. It was demoted to a weak signal. That change was not tuned on the held-out set. The held-out set was re-run once to check, and every count was identical (`eval/runs/heldout-2026-12-17-rerun-after-stalled-fix.json`). The main-set and curve tables below are from after the fix. Only the no-memory and keyword-RAG rows changed. It has 13 reworded repeats (new wording, timestamps, IDs and log order; one is a reworded refund conflict whose right answer is to escalate) and 3 look-alike negatives with a different root cause, where the right answer is to escalate.

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Exact cause (cases with a known answer) | 0/12 (95% CI 0–24%) | 9/12 (95% CI 47–91%) | 12/12 (95% CI 76–100%) |
| Right past incident in top 3 | 0/12 (95% CI 0–24%) | 9/12 (95% CI 47–91%) | 12/12 (95% CI 76–100%) |
| Right failure family | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right escalation call | 11/16 (95% CI 44–86%) | 10/16 (95% CI 39–82%) | 14/16 (95% CI 64–97%) |
| Confidently wrong (lower is better) | 13/16 (95% CI 57–93%) | 3/16 (95% CI 7–43%) | 2/16 (95% CI 3–36%) |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 23.5 / 38.7 ms |

**Why the denominators differ** (generated from the run file):
- Exact cause (cases with a known answer): 12/16: counted only on cases with one approved cause. Excluded 4 whose right answer is to escalate: "Refund run hung behind locks" (reworded); "Checkout DB pool exhausted by analytics query" (negative); "Provider 429s after marketing campaign" (negative); "Webhook backlog from slow partner endpoint" (negative).
- Right past incident in top 3: 12/16: counted only on cases with a known past incident to find. Excluded 4: "Refund run hung behind locks" (reworded); "Checkout DB pool exhausted by analytics query" (negative); "Provider 429s after marketing campaign" (negative); "Webhook backlog from slow partner endpoint" (negative).
- Right failure family: 15/16: counted only on cases that belong to one of the four failure families. Excluded 1 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Refund run hung behind locks" (reworded).
- Right escalation call: 16/16: every case counts.
- Confidently wrong (lower is better): 16/16: every case counts.

Per case:

| Case | Kind | No memory | Keyword RAG (BM25) | Hindsight |
|---|---|---|---|---|
| Payments stuck at confirmation step | reworded | abstained | abstained | correct |
| Cart checkout times out under load | reworded | confident wrong | correct | correct |
| Order API 503s during settlement window | reworded | confident wrong | correct | correct |
| Upstream acquirer rejecting authorizations | reworded | confident wrong | abstained | correct |
| Spike of throttled card auths | reworded | confident wrong | correct | correct |
| PSP calls failing with rate limit errors | reworded | confident wrong | correct | correct |
| Merchant notifications arriving hours late | reworded | confident wrong | correct | correct |
| Event delivery lag on one shard | reworded | confident wrong | correct | correct |
| Outbound webhooks queued, not sent | reworded | confident wrong | correct | correct |
| Partner integration calls failing SSL | reworded | confident wrong | correct | correct |
| Webhook sender cannot reach partner | reworded | confident wrong | correct | correct |
| Refund run hung behind locks | reworded | abstained correctly | abstained correctly | abstained correctly |
| Settlement holding all DB connections again | reworded | abstained | abstained | correct |
| Checkout DB pool exhausted by analytics query | negative | confident wrong | confident wrong | confident wrong |
| Provider 429s after marketing campaign | negative | confident wrong | confident wrong | abstained correctly |
| Webhook backlog from slow partner endpoint | negative | confident wrong | confident wrong | confident wrong |

What this shows:
- On reworded repeats Hindsight named the approved cause in 12/12 cases. BM25 got 9/12 and missed three rewordings with little word overlap.
- **Look-alike negatives are Hindsight's weak spot.** "Checkout DB pool exhausted by analytics query" and "Webhook backlog from slow partner endpoint" share symptoms with past incidents but have a different cause. Hindsight matched them to the old incident and answered confidently wrong. BM25 did the same on all three. Similarity on symptoms cannot tell apart causes the logs only hint at. This is the main open problem.
- The no-memory baseline gets 13/15 on family, the same as the others: its generic answers are in the right family. It cannot name a specific cause.

## 3. 20 incidents in order, from an empty bank

Each system answers before the approved outcome is retained. On a first sighting the right answer is to escalate. On a repeat (usually reworded) it is the approved cause.

| System | Right (correct + right escalations) | Correct | Right escalations | Missed | Confidently wrong |
|---|---:|---:|---:|---:|---:|
| No memory | 1/20 (95% CI 1–24%) | 0 | 1 | 2 | 17/20 (95% CI 64–95%) |
| Keyword RAG (BM25) | 18/20 (95% CI 70–97%) | 13 | 5 | 2 | 0/20 (95% CI 0–16%) |
| Hindsight | 20/20 (95% CI 84–100%) | 15 | 5 | 0 | 0/20 (95% CI 0–16%) |

The two-case gap between keyword RAG and Hindsight (18/20 vs 20/20) is **not statistically significant**: the intervals overlap almost entirely. Keyword RAG escalated two repeats it should have answered (it missed them). Neither memory system was ever confidently wrong in the sequence.

## Similarity thresholds

Measured on the evaluation bank: exact repeats score 0.73–0.82, paraphrases 0.44–0.61, and unrelated incidents at most 0.47. `SIM_STRONG = 0.70` matches on its own. `SIM_WEAK = 0.50` matches only when no keyword family contradicts it. See ARCHITECTURE.md for exactly which score this is.

## Limits

Small invented datasets, one embedding model, rules-only ranking in these runs, and the policy can only answer with approved labels. With a Groq key the same runs send eligible cases to Groq. Report a run as mixed when any side falls back. Report paired Groq cases separately.
