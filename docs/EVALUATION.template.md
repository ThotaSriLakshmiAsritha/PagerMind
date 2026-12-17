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

## 0. {{v3_label}}

`eval/heldout_v3.json` (15 cases: 8 reworded repeats, 4 look-alikes, 3 novel) was written and committed before the last round of accuracy changes and was never tuned on. It was run once, rules-only, with the code at tag `demo-safe` (`heldout_v3-2026-12-17.json`). The accuracy changes that followed (see [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md)) gave identical results on it and are kept on branch `accuracy-try`, not merged.

{{v3}}

{{v3_note}}

Per case:

{{v3_cases}}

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

{{heldout}}

Per case:

{{heldout_cases}}

### Held-out re-run after the confirmation fix (not blind)

The same 16 cases run once more, rules-only, with the current code (`heldout-after-fix-2026-12-17.json`). This is **not a blind test**: the set's results were seen before the fix was written. The original run is unchanged and shown next to it. The UI's **Run held-out set** button runs this configuration and carries the same label.

{{heldout_after_fix}}

Per case, after the fix:

{{heldout_after_fix_cases}}

What this shows:
- On reworded repeats Hindsight named the approved cause in 12/12 cases. BM25 got 9/12 and missed three rewordings with little word overlap.
- **Hindsight was confidently wrong on 2 of the 3 look-alikes**: "Checkout DB pool exhausted by analytics query" and "Webhook backlog from slow partner endpoint" share symptoms with past incidents but have a different cause. Similarity on symptoms cannot tell causes apart. Section 4 is the fix and its test.
- The no-memory baseline gets 13/15 on family, the same as the others: its generic answers are in the right family. It cannot name a specific cause.

### Held-out with Groq (same policy, same cases)

{{heldout_paired}}

Groq answered every eligible case (no fallbacks; 44 replies, the rest of the `groq_requests` count in the run file were per-minute 429s that were waited out and retried). **Groq did not fix the look-alikes**, and it made one reworded repeat worse: on "Spike of throttled card auths" it ranked the generic "Provider rate limiting" above the remembered "Unbounded gateway retries", for both memory systems. Hindsight with Groq: 11/12 exact cause, 3/16 confidently wrong.

**Groq tiering (added after this run, motivated by it).** Candidates are now split server-side into tiers: memory cause confirmed by today's logs > unconfirmed memory cause > generic family cause. Groq may reorder only within a tier; a reply that crosses tiers is re-sorted (stable within each tier) and the card says so. With the captured reply for "Spike of throttled card auths" the remembered cause now stays first (regression test in `backend/tests/test_groq_tiers.py`). Because this rule was written after seeing the held-out Groq result, **the held-out Groq numbers are no longer a blind test of it**, and no Groq run has been spent re-measuring it.

## 2. Main set (24 cases): thresholds were tuned on this set

6 repeats, 6 paraphrases, 2 cascades, 2 decoys, 2 conflicts, 5 novel, 1 prompt injection. The similarity thresholds (0.70 / 0.50) were chosen on this bank and this kind of alert, so **this table flatters Hindsight**. Before the fix, rules-only:

{{main}}

Before the fix, rules-only vs Groq (`main-groq-2026-12-17.json`). **This Groq run is mixed:** the 100-requests/day quota ran out partway, so 4–5 eligible answers per system fell back to rules (`Groq HTTP 429`, recorded per case). Every count matches the rules-only run. Re-running it after the quota resets reuses the cached replies and only spends the missing ones.

{{main_paired}}

After the fix, rules-only (`main-after-fix-2026-12-17.json`, same cases, same bank):

{{main_after_fix}}

## 3. 20 incidents in order, from an empty bank

Each system answers before the approved outcome is retained. On a first sighting the right answer is to escalate; on a repeat (usually reworded) it is the approved cause. No model is in this loop (it measures retrieval and policy only), so a Groq run would be identical; none was spent on it.

Before the fix:

{{curve}}

After the fix (each retained record gets the suggested cause signature, as if the reviewer accepted it unedited):

{{curve_after_fix}}

Before the fix, the two-case gap between keyword RAG and Hindsight (18/20 vs 20/20) is not statistically significant. After the fix Hindsight is 17/20 and keyword RAG 15/20; neither was ever confidently wrong in the sequence.

## 3b. Token-level signature matching (tuned on the main set only)

A signature pattern now matches when its key tokens appear in one normalized log line: timestamps and IDs removed, numbers dropped except 4xx/5xx status codes, stopwords ignored in the pattern ("no" and "not" are kept), simple stemming (leases/lease, retries/retry, expired/expire). Before (`main-after-fix`, `curve-after-fix`) → after (`main-sigmatch-2026-12-17.json`, `curve-sigmatch-2026-12-17.json`), rules-only:

Main set:

{{main_sigmatch_ba}}

20-incident curve:

{{curve_sigmatch_ba}}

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

{{v2}}

Rules-only vs Groq:

{{v2_paired}}

Per case (rules-only; the Groq run has the same outcome on every case):

{{v2_cases}}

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
