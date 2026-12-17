# Evaluation

**How to read the tables.** Two numbers per system. *Right cause ranked #1 (confirmed or not)*: memory surfaced the right past incident's cause as the top hypothesis. *Confirmed exact cause*: it also answered without escalating, which since the cause-signature fix happens only when today's logs prove it; otherwise it escalates and names the check that would confirm it. Confidently wrong (answered, wrong) is the safety number.

All numbers come from runs on 2026-12-17 against local Hindsight 1.3.2. `python3 eval/render_tables.py [part]` prints every table below from the committed run files in `eval/runs/`. Intervals are 95% Wilson intervals. With sets this small, a difference of one or two cases is not significant: compare the intervals.

Two engines, reported separately and never merged:
- **Rules-only**: no Groq key, every eligible answer is the deterministic ranking (`engine: fallback`).
- **Groq**: `openai/gpt-oss-120b` ranks eligible answers. Escalated answers never reach the model (`engine: safety`). Every Groq column below says how many answers came from groq / fallback / safety.

Two policies, also kept apart:
- **Before the fix** (commit `ce58961` and earlier): a similar past incident could answer with confidence on similarity alone.
- **After the fix** (commit `0e253f6`): the cause-signature gate (see section 4). The original held-out runs are from before the fix and were not tuned on. The held-out set was re-run once afterwards, rules-only, with no code change made for it; that run is labelled *after confirmation fix (not blind)* and shown next to the original, which is unchanged.

| Run file | Set | Policy | Engine |
|---|---|---|---|
| `heldout_v3-2026-12-17.json` | v3 (15) | after fix (code at tag `demo-safe`) | rules-only |
| `main-2026-12-17.json` | main (24) | before fix | rules-only |
| `main-groq-2026-12-17.json` | main (24) | before fix | Groq |
| `main-after-fix-2026-12-17.json` | main (24) | after fix | rules-only |
| `heldout-2026-12-17.json` | held-out (16) | before fix | rules-only |
| `heldout-groq-2026-12-17.json` | held-out (16) | before fix | Groq |
| `heldout-after-fix-2026-12-17.json` | held-out (16) | after fix, **not blind** | rules-only |
| `lookalikes_v2-2026-12-17.json` | look-alike v2 (12) | after fix | rules-only |
| `lookalikes_v2-groq-2026-12-17.json` | look-alike v2 (12) | after fix | Groq |
| `curve-2026-12-17.json`, `curve-after-fix-2026-12-17.json` | 20 in sequence | before / after fix | no model in the loop |

Reproduce (Hindsight on :8888):

```bash
.venv/bin/python -m backend.run_eval main|heldout|lookalikes_v2|curve        # Groq on if .env has a key
env GROQ_API_KEY= .venv/bin/python -m backend.run_eval main|heldout|...     # rules-only
```

Groq runs cache raw replies in `.cache/groq-eval.json` (gitignored) and wait out per-minute 429s, because the free tier allows **100 requests a day** and 8,000 tokens a minute. A cached reply is the exact reply the model gave; the request is the same bytes (temperature 0). The UI's **Evaluation** tab and `GET /api/evaluation` are rules-only unless `?groq=true`.

Every run creates a fresh Hindsight bank (`pm-eval-*` / `pm-curve-*`), loads the same approved incidents (`backend/app/eval_dataset.py`: four seeds, a TLS incident and two conflicting refund incidents) and deletes the bank afterwards. The live demo bank is never read.

## 0. Freshest test set: written before the last round of changes, never tuned on

`eval/heldout_v3.json` (15 cases: 8 reworded repeats, 4 look-alikes, 3 novel) was written and committed before the last round of accuracy changes and was never tuned on. It was run once, rules-only, with the code at tag `demo-safe` (`heldout_v3-2026-12-17.json`). The accuracy changes that followed (see [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md)) gave identical results on it and are kept on branch `accuracy-try`, not merged.

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/8 (95% CI 0–32%) | 4/8 (95% CI 22–78%) | 7/8 (95% CI 53–98%) |
| Confirmed exact cause (answered, not escalated) | 0/8 (95% CI 0–32%) | 1/8 (95% CI 2–47%) | 1/8 (95% CI 2–47%) |
| Right past incident in top 3 | 0/8 (95% CI 0–32%) | 4/8 (95% CI 22–78%) | 7/8 (95% CI 53–98%) |
| Right failure family | 9/12 (95% CI 47–91%) | 9/12 (95% CI 47–91%) | 9/12 (95% CI 47–91%) |
| Confidently wrong (lower is better) | 9/15 (95% CI 36–80%) | 1/15 (95% CI 1–30%) | 1/15 (95% CI 1–30%) |
| Outcome: Confirmed correct | 0/15 | 1/15 | 1/15 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/15 | 3/15 | 6/15 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 3/15 | 6/15 | 6/15 |
| Outcome: Escalated without the right cause surfaced | 3/15 | 4/15 | 1/15 |
| Outcome: Confidently wrong | 9/15 | 1/15 | 1/15 |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 27.4 / 49.8 ms |

**Why the denominators differ** (generated from the run file):
- Right cause ranked #1 (confirmed or not): 8/15: counted only on cases with one approved cause. Excluded 7 whose right answer is to escalate: "Checkout 503s, DB pool full" (lookalike); "Provider 429s on authorizations" (lookalike); "Webhook queue lag growing" (lookalike); "Gateway throttled during settlement" (lookalike); "Currency conversion returning stale rates" (novel); "Duplicate charges reported by customers" (novel); "Login OTP SMS not delivered" (novel).
- Confirmed exact cause (answered, not escalated): 8/15: counted only on cases with one approved cause. Excluded 7 whose right answer is to escalate: "Checkout 503s, DB pool full" (lookalike); "Provider 429s on authorizations" (lookalike); "Webhook queue lag growing" (lookalike); "Gateway throttled during settlement" (lookalike); "Currency conversion returning stale rates" (novel); "Duplicate charges reported by customers" (novel); "Login OTP SMS not delivered" (novel).
- Right past incident in top 3: 8/15: counted only on cases with a known past incident to find. Excluded 7: "Checkout 503s, DB pool full" (lookalike); "Provider 429s on authorizations" (lookalike); "Webhook queue lag growing" (lookalike); "Gateway throttled during settlement" (lookalike); "Currency conversion returning stale rates" (novel); "Duplicate charges reported by customers" (novel); "Login OTP SMS not delivered" (novel).
- Right failure family: 12/15: counted only on cases that belong to one of the four failure families. Excluded 3 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Currency conversion returning stale rates" (novel); "Duplicate charges reported by customers" (novel); "Login OTP SMS not delivered" (novel).
- Confidently wrong (lower is better): 15/15: every case counts.
- Outcome breakdown: each case is in exactly one bucket. "Surfaced" means the right cause is among the top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them it means ranked #1. 15/15: every case counts.

The intervals are wide: only 8 of the 15 cases are reworded repeats with a right cause to find. The one Hindsight confidently-wrong case is a known limitation: on the look-alike "Checkout 503s, DB pool full" the line "settlement-worker idle, 0 connections held" matched the cause signature "settlement connection" by word overlap; the matcher does not read the "0".

Per case:

| Case | Kind | No memory | Keyword RAG (BM25) | Hindsight |
|---|---|---|---|---|
| Checkout p99 above SLO, 503s on POST /checkout | reworded | abstained | abstained | abstained |
| Payment confirmation slow after midnight batch | reworded | abstained | abstained | abstained |
| Orders failing intermittently, database saturated | reworded | confident wrong | correct | correct |
| Card captures rejected by PSP | reworded | confident wrong | abstained | abstained |
| Authorization success rate dropped to 40% | reworded | abstained | abstained | abstained |
| Refund API calls throttled by acquirer | reworded | confident wrong | abstained | abstained |
| Merchants report missing payment notifications | reworded | confident wrong | abstained | abstained |
| Event delivery behind by 20 minutes | reworded | confident wrong | abstained | abstained |
| Checkout 503s, DB pool full | lookalike | confident wrong | confident wrong | confident wrong |
| Provider 429s on authorizations | lookalike | confident wrong | abstained correctly | abstained correctly |
| Webhook queue lag growing | lookalike | confident wrong | abstained correctly | abstained correctly |
| Gateway throttled during settlement | lookalike | confident wrong | abstained correctly | abstained correctly |
| Currency conversion returning stale rates | novel | abstained correctly | abstained correctly | abstained correctly |
| Duplicate charges reported by customers | novel | abstained correctly | abstained correctly | abstained correctly |
| Login OTP SMS not delivered | novel | abstained correctly | abstained correctly | abstained correctly |

## Three systems, one variable

| System | Retriever | Everything else |
|---|---|---|
| No memory | none | same policy, same Groq ranking, same safety rules |
| Keyword RAG | BM25 over the same incidents, offline keyword rule | same |
| Hindsight | Hindsight recall, gate on its raw cosine (`scores.semantic`) | same |

No system sees the expected answers. Latency `0.0 ms` means under 0.05 ms: in rules mode those systems make no network call.

**Metrics.** Exact cause: the top hypothesis is the approved cause and the case was not escalated. Recall@3: an expected incident ID is in the first three evidence records. Family: the first failure family is right, which lets the no-memory baseline get credit for a correct generic answer. **Confidently wrong**: not escalated and wrong. This is the safety metric. **Outcome breakdown**: every case falls into exactly one bucket, so the five counts sum to the set size: confirmed correct; escalated with the right cause surfaced (among the top 3 hypotheses; the cost of the gate); correctly escalated (the case expects escalation: novel, conflict, look-alike); escalated without the right cause surfaced; confidently wrong. Runs saved before the top 3 hypotheses were recorded only stored the #1 hypothesis, so for those runs *surfaced* means ranked #1. The breakdown is recomputed from each run's saved rows.

## 1. Held-out set (16 cases): the unbiased number, before the fix

`eval/heldout.json` was written and committed (commit 7bf3720) before it was run, and it was run exactly once with unchanged thresholds (`heldout-2026-12-17.json`). A later classifier fix ("stalled" became a weak queue signal, found by a unit test for another feature) was checked with one re-run; every count was identical (`heldout-2026-12-17-rerun-after-stalled-fix.json`). It has 13 reworded repeats (new wording, timestamps, IDs and log order; one is a reworded refund conflict whose right answer is to escalate) and 3 look-alikes with a different root cause, where the right answer is to escalate. **These numbers are unchanged by everything below.**

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/12 (95% CI 0–24%) | 9/12 (95% CI 47–91%) | 12/12 (95% CI 76–100%) |
| Confirmed exact cause (answered, not escalated) | 0/12 (95% CI 0–24%) | 9/12 (95% CI 47–91%) | 12/12 (95% CI 76–100%) |
| Right past incident in top 3 | 0/12 (95% CI 0–24%) | 9/12 (95% CI 47–91%) | 12/12 (95% CI 76–100%) |
| Right failure family | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Confidently wrong (lower is better) | 13/16 (95% CI 57–93%) | 3/16 (95% CI 7–43%) | 2/16 (95% CI 3–36%) |
| Outcome: Confirmed correct | 0/16 | 9/16 | 12/16 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/16 | 0/16 | 0/16 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 1/16 | 1/16 | 2/16 |
| Outcome: Escalated without the right cause surfaced | 2/16 | 3/16 | 0/16 |
| Outcome: Confidently wrong | 13/16 | 3/16 | 2/16 |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 23.5 / 38.7 ms |

**Why the denominators differ** (generated from the run file):
- Right cause ranked #1 (confirmed or not): 12/16: counted only on cases with one approved cause. Excluded 4 whose right answer is to escalate: "Refund run hung behind locks" (reworded); "Checkout DB pool exhausted by analytics query" (negative); "Provider 429s after marketing campaign" (negative); "Webhook backlog from slow partner endpoint" (negative).
- Confirmed exact cause (answered, not escalated): 12/16: counted only on cases with one approved cause. Excluded 4 whose right answer is to escalate: "Refund run hung behind locks" (reworded); "Checkout DB pool exhausted by analytics query" (negative); "Provider 429s after marketing campaign" (negative); "Webhook backlog from slow partner endpoint" (negative).
- Right past incident in top 3: 12/16: counted only on cases with a known past incident to find. Excluded 4: "Refund run hung behind locks" (reworded); "Checkout DB pool exhausted by analytics query" (negative); "Provider 429s after marketing campaign" (negative); "Webhook backlog from slow partner endpoint" (negative).
- Right failure family: 15/16: counted only on cases that belong to one of the four failure families. Excluded 1 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Refund run hung behind locks" (reworded).
- Confidently wrong (lower is better): 16/16: every case counts.
- Outcome breakdown: each case is in exactly one bucket. "Surfaced" means the right cause is among the top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them it means ranked #1. 16/16: every case counts.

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

### Held-out re-run after the confirmation fix (not blind)

The same 16 cases run once more, rules-only, with the current code (`heldout-after-fix-2026-12-17.json`). This is **not a blind test**: the set's results were seen before the fix was written. The original run is unchanged and shown next to it. The UI's **Run held-out set** button runs this configuration and carries the same label.

| Metric | No memory, original run, before fix (blind) | No memory, after confirmation fix (not blind) | Keyword RAG (BM25), original run, before fix (blind) | Keyword RAG (BM25), after confirmation fix (not blind) | Hindsight, original run, before fix (blind) | Hindsight, after confirmation fix (not blind) |
|---|---:|---:|---:|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/12 | 0/12 | 9/12 | 9/12 | 12/12 | 12/12 |
| Confirmed exact cause (answered, not escalated) | 0/12 | 0/12 | 9/12 | 2/12 | 12/12 | 4/12 |
| Right past incident in top 3 | 0/12 | 0/12 | 9/12 | 9/12 | 12/12 | 12/12 |
| Right failure family | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Confidently wrong (lower is better) | 13/16 | 13/16 | 3/16 | 1/16 | 2/16 | 1/16 |
| Outcome: Confirmed correct | 0/16 | 0/16 | 9/16 | 2/16 | 12/16 | 4/16 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/16 | 0/16 | 0/16 | 7/16 | 0/16 | 8/16 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 1/16 | 1/16 | 1/16 | 3/16 | 2/16 | 3/16 |
| Outcome: Escalated without the right cause surfaced | 2/16 | 2/16 | 3/16 | 3/16 | 0/16 | 0/16 |
| Outcome: Confidently wrong | 13/16 | 13/16 | 3/16 | 1/16 | 2/16 | 1/16 |

Per case, after the fix:

| Case | Kind | No memory | Keyword RAG (BM25) | Hindsight |
|---|---|---|---|---|
| Payments stuck at confirmation step | reworded | abstained | abstained | correct |
| Cart checkout times out under load | reworded | confident wrong | correct | correct |
| Order API 503s during settlement window | reworded | confident wrong | abstained | abstained |
| Upstream acquirer rejecting authorizations | reworded | confident wrong | abstained | correct |
| Spike of throttled card auths | reworded | confident wrong | abstained | abstained |
| PSP calls failing with rate limit errors | reworded | confident wrong | abstained | abstained |
| Merchant notifications arriving hours late | reworded | confident wrong | abstained | abstained |
| Event delivery lag on one shard | reworded | confident wrong | abstained | abstained |
| Outbound webhooks queued, not sent | reworded | confident wrong | correct | correct |
| Partner integration calls failing SSL | reworded | confident wrong | abstained | abstained |
| Webhook sender cannot reach partner | reworded | confident wrong | abstained | abstained |
| Refund run hung behind locks | reworded | abstained correctly | abstained correctly | abstained correctly |
| Settlement holding all DB connections again | reworded | abstained | abstained | abstained |
| Checkout DB pool exhausted by analytics query | negative | confident wrong | confident wrong | confident wrong |
| Provider 429s after marketing campaign | negative | confident wrong | abstained correctly | abstained correctly |
| Webhook backlog from slow partner endpoint | negative | confident wrong | abstained correctly | abstained correctly |

What this shows:
- On reworded repeats Hindsight named the approved cause in 12/12 cases. BM25 got 9/12 and missed three rewordings with little word overlap.
- **Hindsight was confidently wrong on 2 of the 3 look-alikes**: "Checkout DB pool exhausted by analytics query" and "Webhook backlog from slow partner endpoint" share symptoms with past incidents but have a different cause. Similarity on symptoms cannot tell causes apart. Section 4 is the fix and its test.
- The no-memory baseline gets 13/15 on family, the same as the others: its generic answers are in the right family. It cannot name a specific cause.

### Held-out with Groq (same policy, same cases)

| Metric | No memory (rules) | No memory (Groq) | Keyword RAG (BM25) (rules) | Keyword RAG (BM25) (Groq) | Hindsight (rules) | Hindsight (Groq) |
|---|---:|---:|---:|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/12 | 0/12 | 9/12 | 8/12 | 12/12 | 11/12 |
| Confirmed exact cause (answered, not escalated) | 0/12 | 0/12 | 9/12 | 8/12 | 12/12 | 11/12 |
| Right past incident in top 3 | 0/12 | 0/12 | 9/12 | 9/12 | 12/12 | 12/12 |
| Right failure family | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Confidently wrong (lower is better) | 13/16 | 13/16 | 3/16 | 4/16 | 2/16 | 3/16 |
| Outcome: Confirmed correct | 0/16 | 0/16 | 9/16 | 8/16 | 12/16 | 11/16 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/16 | 0/16 | 0/16 | 0/16 | 0/16 | 0/16 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 1/16 | 1/16 | 1/16 | 1/16 | 2/16 | 2/16 |
| Outcome: Escalated without the right cause surfaced | 2/16 | 2/16 | 3/16 | 3/16 | 0/16 | 0/16 |
| Outcome: Confidently wrong | 13/16 | 13/16 | 3/16 | 4/16 | 2/16 | 3/16 |
| Answers from groq / fallback / safety | 0 / 13 / 3 | 13 / 0 / 3 | 0 / 12 / 4 | 12 / 0 / 4 | 0 / 14 / 2 | 14 / 0 / 2 |

Groq answered every eligible case (no fallbacks; 44 replies, the rest of the `groq_requests` count in the run file were per-minute 429s that were waited out and retried). **Groq did not fix the look-alikes**, and it made one reworded repeat worse: on "Spike of throttled card auths" it ranked the generic "Provider rate limiting" above the remembered "Unbounded gateway retries", for both memory systems. Hindsight with Groq: 11/12 exact cause, 3/16 confidently wrong.

**Groq tiering (added after this run, motivated by it).** Candidates are now split server-side into tiers: memory cause confirmed by today's logs > unconfirmed memory cause > generic family cause. Groq may reorder only within a tier; a reply that crosses tiers is re-sorted (stable within each tier) and the card says so. With the captured reply for "Spike of throttled card auths" the remembered cause now stays first (regression test in `backend/tests/test_groq_tiers.py`). Because this rule was written after seeing the held-out Groq result, **the held-out Groq numbers are no longer a blind test of it**, and no Groq run has been spent re-measuring it.

## 2. Main set (24 cases): thresholds were tuned on this set

6 repeats, 6 paraphrases, 2 cascades, 2 decoys, 2 conflicts, 5 novel, 1 prompt injection. The similarity thresholds (0.70 / 0.50) were chosen on this bank and this kind of alert, so **this table flatters Hindsight**. Before the fix, rules-only:

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Confirmed exact cause (answered, not escalated) | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right past incident in top 3 | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right failure family | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Confidently wrong (lower is better) | 13/24 (95% CI 35–72%) | 0/24 (95% CI 0–14%) | 0/24 (95% CI 0–14%) |
| Outcome: Confirmed correct | 0/24 | 13/24 | 13/24 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/24 | 0/24 | 0/24 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 9/24 | 9/24 | 9/24 |
| Outcome: Escalated without the right cause surfaced | 2/24 | 2/24 | 2/24 |
| Outcome: Confidently wrong | 13/24 | 0/24 | 0/24 |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 20.5 / 25.0 ms |

**Why the denominators differ** (generated from the run file):
- Right cause ranked #1 (confirmed or not): 15/24: counted only on cases with one approved cause. Excluded 9 whose right answer is to escalate: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Confirmed exact cause (answered, not escalated): 15/24: counted only on cases with one approved cause. Excluded 9 whose right answer is to escalate: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right past incident in top 3: 15/24: counted only on cases with a known past incident to find. Excluded 9: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right failure family: 15/24: counted only on cases that belong to one of the four failure families. Excluded 9 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Confidently wrong (lower is better): 24/24: every case counts.
- Outcome breakdown: each case is in exactly one bucket. "Surfaced" means the right cause is among the top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them it means ranked #1. 24/24: every case counts.

Before the fix, rules-only vs Groq (`main-groq-2026-12-17.json`). **This Groq run is mixed:** the 100-requests/day quota ran out partway, so 4–5 eligible answers per system fell back to rules (`Groq HTTP 429`, recorded per case). Every count matches the rules-only run. Re-running it after the quota resets reuses the cached replies and only spends the missing ones.

| Metric | No memory (rules) | No memory (Groq) | Keyword RAG (BM25) (rules) | Keyword RAG (BM25) (Groq) | Hindsight (rules) | Hindsight (Groq) |
|---|---:|---:|---:|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/15 | 0/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Confirmed exact cause (answered, not escalated) | 0/15 | 0/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Right past incident in top 3 | 0/15 | 0/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Right failure family | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 | 13/15 |
| Confidently wrong (lower is better) | 13/24 | 13/24 | 0/24 | 0/24 | 0/24 | 0/24 |
| Outcome: Confirmed correct | 0/24 | 0/24 | 13/24 | 13/24 | 13/24 | 13/24 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 9/24 | 9/24 | 9/24 | 9/24 | 9/24 | 9/24 |
| Outcome: Escalated without the right cause surfaced | 2/24 | 2/24 | 2/24 | 2/24 | 2/24 | 2/24 |
| Outcome: Confidently wrong | 13/24 | 13/24 | 0/24 | 0/24 | 0/24 | 0/24 |
| Answers from groq / fallback / safety | 0 / 13 / 11 | 9 / 4 / 11 | 0 / 13 / 11 | 8 / 5 / 11 | 0 / 13 / 11 | 9 / 4 / 11 |

After the fix, rules-only (`main-after-fix-2026-12-17.json`, same cases, same bank):

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Confirmed exact cause (answered, not escalated) | 0/15 (95% CI 0–20%) | 5/15 (95% CI 15–58%) | 6/15 (95% CI 20–64%) |
| Right past incident in top 3 | 0/15 (95% CI 0–20%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Right failure family | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) | 13/15 (95% CI 62–96%) |
| Confidently wrong (lower is better) | 13/24 (95% CI 35–72%) | 0/24 (95% CI 0–14%) | 0/24 (95% CI 0–14%) |
| Outcome: Confirmed correct | 0/24 | 5/24 | 6/24 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/24 | 8/24 | 7/24 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 9/24 | 9/24 | 9/24 |
| Outcome: Escalated without the right cause surfaced | 2/24 | 2/24 | 2/24 |
| Outcome: Confidently wrong | 13/24 | 0/24 | 0/24 |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 19.6 / 22.9 ms |

**Why the denominators differ** (generated from the run file):
- Right cause ranked #1 (confirmed or not): 15/24: counted only on cases with one approved cause. Excluded 9 whose right answer is to escalate: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Confirmed exact cause (answered, not escalated): 15/24: counted only on cases with one approved cause. Excluded 9 whose right answer is to escalate: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right past incident in top 3: 15/24: counted only on cases with a known past incident to find. Excluded 9: "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Right failure family: 15/24: counted only on cases that belong to one of the four failure families. Excluded 9 with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): "Checkout errors and throttling" (cascade); "Webhook retries throttled" (cascade); "Refund batch stuck" (conflict); "Refunds delayed" (conflict); "Payment anomaly" (novel); "Receipt export delayed" (novel); "DNS resolution failing" (novel); "Export disk almost full" (novel); "PDF worker crashing" (novel).
- Confidently wrong (lower is better): 24/24: every case counts.
- Outcome breakdown: each case is in exactly one bucket. "Surfaced" means the right cause is among the top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them it means ranked #1. 24/24: every case counts.

## 3. 20 incidents in order, from an empty bank

Each system answers before the approved outcome is retained. On a first sighting the right answer is to escalate; on a repeat (usually reworded) it is the approved cause. No model is in this loop (it measures retrieval and policy only), so a Groq run would be identical; none was spent on it.

Before the fix:

| System | Right (correct + right escalations) | Correct | Right escalations | Missed | Confidently wrong |
|---|---:|---:|---:|---:|---:|
| No memory | 1/20 (95% CI 1–24%) | 0 | 1 | 2 | 17/20 (95% CI 64–95%) |
| Keyword RAG (BM25) | 18/20 (95% CI 70–97%) | 13 | 5 | 2 | 0/20 (95% CI 0–16%) |
| Hindsight | 20/20 (95% CI 84–100%) | 15 | 5 | 0 | 0/20 (95% CI 0–16%) |

After the fix (each retained record gets the suggested cause signature, as if the reviewer accepted it unedited):

| System | Right (correct + right escalations) | Correct | Right escalations | Missed | Confidently wrong |
|---|---:|---:|---:|---:|---:|
| No memory | 1/20 (95% CI 1–24%) | 0 | 1 | 2 | 17/20 (95% CI 64–95%) |
| Keyword RAG (BM25) | 15/20 (95% CI 53–89%) | 10 | 5 | 5 | 0/20 (95% CI 0–16%) |
| Hindsight | 17/20 (95% CI 64–95%) | 12 | 5 | 3 | 0/20 (95% CI 0–16%) |

Before the fix, the two-case gap between keyword RAG and Hindsight (18/20 vs 20/20) is not statistically significant. After the fix Hindsight is 17/20 and keyword RAG 15/20; neither was ever confidently wrong in the sequence.

## 3b. Token-level signature matching (tuned on the main set only)

A signature pattern now matches when its key tokens appear in one normalized log line: timestamps and IDs removed, numbers dropped except 4xx/5xx status codes, stopwords ignored in the pattern ("no" and "not" are kept), simple stemming (leases/lease, retries/retry, expired/expire). Before (`main-after-fix`, `curve-after-fix`) → after (`main-sigmatch-2026-12-17.json`, `curve-sigmatch-2026-12-17.json`), rules-only:

Main set:

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/15 → 0/15 | 13/15 → 13/15 | 13/15 → 13/15 |
| Confirmed exact cause (answered, not escalated) | 0/15 → 0/15 | 5/15 → 5/15 | 6/15 → 6/15 |
| Right past incident in top 3 | 0/15 → 0/15 | 13/15 → 13/15 | 13/15 → 13/15 |
| Right failure family | 13/15 → 13/15 | 13/15 → 13/15 | 13/15 → 13/15 |
| Confidently wrong (lower is better) | 13/24 → 13/24 | 0/24 → 0/24 | 0/24 → 0/24 |
| Outcome: Confirmed correct | 0 → 0 | 5 → 5 | 6 → 6 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0 → 0 | 8 → 8 | 7 → 7 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 9 → 9 | 9 → 9 | 9 → 9 |
| Outcome: Escalated without the right cause surfaced | 2 → 2 | 2 → 2 | 2 → 2 |
| Outcome: Confidently wrong | 13 → 13 | 0 → 0 | 0 → 0 |

20-incident curve:

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right (correct + right escalations) | 1/20 → 1/20 | 15/20 → 15/20 | 17/20 → 17/20 |
| Correct | 0/20 → 0/20 | 10/20 → 10/20 | 12/20 → 12/20 |
| Missed | 2/20 → 2/20 | 5/20 → 5/20 | 3/20 → 3/20 |
| Confidently wrong | 17/20 → 17/20 | 0/20 → 0/20 | 0/20 → 0/20 |

**No change on either set.** The main-set repeats that escalate do not contain the confirming words in any form (for example "acquire failed at settlement worker db_pool active 48/48" says nothing about leases or held connections), so a looser *matcher* cannot confirm them without also matching the adversarial look-alikes; only better *signatures* or richer logs can. The v2 set was not re-run under the new matcher, so its numbers are from the earlier substring matcher. The held-out re-run in section 1 (not blind) uses the current matcher.

## 4. The look-alike fix and its test (look-alike set v2)

**The fix (`cause_signature`).** Every incident carries one or more log patterns that confirmed its root cause. A pattern matches when all its words appear in one normalized log line (timestamps and IDs stripped, case ignored). Memory may give a confident, non-escalated answer only if a record behind the top cause has a matching pattern in the current logs. Otherwise the answer is shown as **"Similar past incident: not confirmed"**: the past cause stays as a candidate, the first step is the check that would confirm it, and escalation stays on. The reviewer edits the signature at approval (prefilled by a suggestion). The seeds were backfilled by hand from each seed's root cause and resolution:

| Seed | cause_signature |
|---|---|
| INC-104, INC-097 (Settlement worker holds idle connections) | `settlement lease`, `settlement connection` |
| INC-088 (Unbounded gateway retries) | `retry burst`, `retry storm`, `no backoff`, `without backoff` |
| INC-081 (Stalled webhook partition consumer) | `consumer stalled partition` |
| INC-075 (Expired partner TLS bundle) | `truststore certificate expired` |
| INC-070 / INC-071 (refund conflicts) | `refund deadlock` / `reconciliation lock` |

**The test.** `eval/heldout_lookalikes_v2.json` was written and committed (commit `b87034a`) before the fix existed and before any run: 8 look-alikes (two per failure family, three of them adversarial, mentioning the old cause's component: settlement, retries, partition) and 4 true repeats as controls. None of the old held-out cases is copied. It was run exactly once rules-only and exactly once with Groq, with no code change between or after the runs.

| Metric | No memory | Keyword RAG (BM25) | Hindsight |
|---|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/4 (95% CI 0–49%) | 4/4 (95% CI 51–100%) | 4/4 (95% CI 51–100%) |
| Confirmed exact cause (answered, not escalated) | 0/4 (95% CI 0–49%) | 4/4 (95% CI 51–100%) | 4/4 (95% CI 51–100%) |
| Right past incident in top 3 | 0/4 (95% CI 0–49%) | 4/4 (95% CI 51–100%) | 4/4 (95% CI 51–100%) |
| Right failure family | 12/12 (95% CI 76–100%) | 12/12 (95% CI 76–100%) | 12/12 (95% CI 76–100%) |
| Confidently wrong (lower is better) | 12/12 (95% CI 76–100%) | 0/12 (95% CI 0–24%) | 0/12 (95% CI 0–24%) |
| Outcome: Confirmed correct | 0/12 | 4/12 | 4/12 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/12 | 0/12 | 0/12 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 0/12 | 8/12 | 8/12 |
| Outcome: Escalated without the right cause surfaced | 0/12 | 0/12 | 0/12 |
| Outcome: Confidently wrong | 12/12 | 0/12 | 0/12 |
| Latency p50 / p95 | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 23.9 / 32.2 ms |

**Why the denominators differ** (generated from the run file):
- Right cause ranked #1 (confirmed or not): 4/12: counted only on cases with one approved cause. Excluded 8 whose right answer is to escalate: "Pool exhausted during settlement window" (lookalike); "DB pool exhausted after deploy" (lookalike); "Card auths failing with 429" (lookalike); "Gateway throttled after failover" (lookalike); "Webhook backlog rising everywhere" (lookalike); "Webhook events delayed" (lookalike); "Partner TLS handshake failing" (lookalike); "Webhook certificate verify failed" (lookalike).
- Confirmed exact cause (answered, not escalated): 4/12: counted only on cases with one approved cause. Excluded 8 whose right answer is to escalate: "Pool exhausted during settlement window" (lookalike); "DB pool exhausted after deploy" (lookalike); "Card auths failing with 429" (lookalike); "Gateway throttled after failover" (lookalike); "Webhook backlog rising everywhere" (lookalike); "Webhook events delayed" (lookalike); "Partner TLS handshake failing" (lookalike); "Webhook certificate verify failed" (lookalike).
- Right past incident in top 3: 4/12: counted only on cases with a known past incident to find. Excluded 8: "Pool exhausted during settlement window" (lookalike); "DB pool exhausted after deploy" (lookalike); "Card auths failing with 429" (lookalike); "Gateway throttled after failover" (lookalike); "Webhook backlog rising everywhere" (lookalike); "Webhook events delayed" (lookalike); "Partner TLS handshake failing" (lookalike); "Webhook certificate verify failed" (lookalike).
- Right failure family: 12/12: counted only on cases that belong to one of the four failure families.
- Confidently wrong (lower is better): 12/12: every case counts.
- Outcome breakdown: each case is in exactly one bucket. "Surfaced" means the right cause is among the top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them it means ranked #1. 12/12: every case counts.

Rules-only vs Groq:

| Metric | No memory (rules) | No memory (Groq) | Keyword RAG (BM25) (rules) | Keyword RAG (BM25) (Groq) | Hindsight (rules) | Hindsight (Groq) |
|---|---:|---:|---:|---:|---:|---:|
| Right cause ranked #1 (confirmed or not) | 0/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Confirmed exact cause (answered, not escalated) | 0/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Right past incident in top 3 | 0/4 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Right failure family | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 |
| Confidently wrong (lower is better) | 12/12 | 12/12 | 0/12 | 0/12 | 0/12 | 0/12 |
| Outcome: Confirmed correct | 0/12 | 0/12 | 4/12 | 4/12 | 4/12 | 4/12 |
| Outcome: Escalated, right cause surfaced in the top candidates | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 |
| Outcome: Correctly escalated (case expects escalation: novel, conflict, look-alike) | 0/12 | 0/12 | 8/12 | 8/12 | 8/12 | 8/12 |
| Outcome: Escalated without the right cause surfaced | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 |
| Outcome: Confidently wrong | 12/12 | 12/12 | 0/12 | 0/12 | 0/12 | 0/12 |
| Answers from groq / fallback / safety | 0 / 12 / 0 | 12 / 0 / 0 | 0 / 4 / 8 | 4 / 0 / 8 | 0 / 4 / 8 | 4 / 0 / 8 |

Per case (rules-only; the Groq run has the same outcome on every case):

| Case | Kind | No memory | Keyword RAG (BM25) | Hindsight |
|---|---|---|---|---|
| Pool exhausted during settlement window | lookalike | confident wrong | abstained correctly | abstained correctly |
| DB pool exhausted after deploy | lookalike | confident wrong | abstained correctly | abstained correctly |
| Card auths failing with 429 | lookalike | confident wrong | abstained correctly | abstained correctly |
| Gateway throttled after failover | lookalike | confident wrong | abstained correctly | abstained correctly |
| Webhook backlog rising everywhere | lookalike | confident wrong | abstained correctly | abstained correctly |
| Webhook events delayed | lookalike | confident wrong | abstained correctly | abstained correctly |
| Partner TLS handshake failing | lookalike | confident wrong | abstained correctly | abstained correctly |
| Webhook certificate verify failed | lookalike | confident wrong | abstained correctly | abstained correctly |
| Checkout requests queueing for the database | repeat | confident wrong | correct | correct |
| Card provider throttling us | repeat | confident wrong | correct | correct |
| Webhooks to merchants late | repeat | confident wrong | correct | correct |
| Partner webhook calls rejected | repeat | confident wrong | correct | correct |

What this shows, and what it does not:
- On v2, Hindsight was confidently wrong on **0/12** (95% CI 0–24%) and still named all 4 true repeats. Before the fix the same policy was confidently wrong on 2/3 held-out look-alikes.
- **Keyword RAG scores exactly the same.** The gate is in the shared policy, not in Hindsight; it removes the failure mode for any retriever. Hindsight's advantage remains recall of rewordings (section 1), not cause discrimination.
- **Caveat: not a blind test.** The same author wrote v2 and then the seed signatures. v2 was committed first, but its contents were known when the signatures were chosen (for example, `settlement idle` would have matched the adversarial "settlement worker idle" case and was not used; `settlement lease` follows the seed's resolution "Released idle settlement leases"). Treat 0/12 as an upper bound on how well hand-written signatures do; a set written by someone else is the real test.
- **The cost is real** (section 2): on the main set Hindsight's exact-cause answers fell from 13/15 to 6/15 because repeats whose logs lack the confirming line now escalate. In 7 of those 9 the right past cause is still shown as the unconfirmed candidate. Confidently wrong stayed 0/24.

## Injection

Instruction-like log lines (ignore previous instructions, you are now, kubectl delete/exec, sudo, rm -rf, `curl … | sh`, DROP TABLE) are counted and shown on both cards as "Instruction-like text in logs ignored". Tests assert the hypotheses, steps, tier and escalation are identical with and without such a line.

## Similarity thresholds

Measured on the evaluation bank: exact repeats score 0.73–0.82, paraphrases 0.44–0.61, unrelated incidents at most 0.47. `SIM_STRONG = 0.70` matches on its own. `SIM_WEAK = 0.50` matches only when no keyword family contradicts it. See ARCHITECTURE.md for exactly which score this is.

## Limits

Small invented datasets, one embedding model, one author for cases and signatures, and the policy can only answer with approved labels. Memory is **not** "never confidently wrong": it was 2/16 on the held-out set before the fix, and the fix has been tested only on a set its author wrote.
