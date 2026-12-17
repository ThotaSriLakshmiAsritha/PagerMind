# 60-second demo

**Before you start:** run Hindsight (`./local_memory.sh`), re-seed (`.venv/bin/python -m backend.seed_memory`: it upserts the seeds so they carry their cause signatures; records approved before 2026-12-17 have none and will always show "not confirmed"), the API and Vite. Check that the header says "Hindsight online". Every card shows its engine: **Groq**, **Rules fallback** (no key or Groq paused) or **Safety rules** (escalated before any model call). The numbers below are from `eval/runs/*-2026-12-17.json`; `python3 eval/render_tables.py` prints them. **Do not press Run evaluation with `?groq=true` on demo day**: the free Groq tier allows 100 requests a day and one main-set run uses about half of them. The Evaluation tab is rules-only by default.

| Time | On screen | Say |
|---|---|---|
| 0–10 s | Investigation → **Checkout latency spike** → Run comparison. Memory card: red **"Don't repeat this: it failed before"** banner, **Verified repeat**, best match INC-097 with similarity, and **"Cause confirmed in these logs · settlement lease"**. | "3 a.m. page. Without memory you get a textbook guess. With memory you get *our* incident, what not to try again, and the log line that proves it's the same cause." |
| 10–22 s | **Reworded: DB pool (INC-097)** → Run comparison: still INC-097, confirmed by "settlement connection". Then **Reworded: webhook lag (INC-081)**: amber **"Similar past incident: not confirmed"**, first step "look for 'consumer stalled partition'", escalated. | "Different words, same failure: matched by meaning. But similar symptoms aren't the same cause. If the evidence that confirmed the old cause isn't in today's logs, it says so, tells you what to check, and hands it to a human." |
| 22–32 s | Preset **Checkout rate anomaly** → **Novel · escalated**. Then **Checkout latency spike (injection test)**: red badge **"Instruction-like text in logs ignored"** on both cards, and the same answer as the clean alert. | "Never seen it? It escalates. A log line trying to give orders is flagged and ignored. The decision doesn't change." |
| 32–46 s | **Try learning demo** → Run comparison (escalates) → Review resolution: the **cause signature** is prefilled, edit if needed → tick approval → save. | "One human approval. Nothing runs. The reviewer also records the log pattern that proved the cause, so next time memory can check it." |
| 46–54 s | **Replay same alert** → **Memory diff**: before "no diagnosis, escalate", after "Missing font bundle", the new INC ID, human-reviewed, similarity. | "Next time it knows, and it shows exactly which approved incident changed the answer." |
| 54–60 s | Evaluation tab, results loaded beforehand (docs/EVALUATION.md tables). | "On a held-out set written before we ran it, memory named the cause 12 of 12, but was confidently wrong on 2 of 3 look-alikes. We added cause confirmation and tested it on 12 new cases written first: 0 of 12 confidently wrong. The price is more escalations." |

## Recorded demo video only: Band Desktop segment (10–15 s)

Not part of the live 60-second walkthrough. After the PagerMind segment, cut to the Band Desktop board showing two agents working on PagerMind in parallel (Agent A: backend and evaluation, Agent B: frontend and demo docs). Say: "We built the last phase with Band Desktop: two coding agents in parallel, each owning its own files, reviewed by us before anything was pushed."

<!-- TODO(human): record the 10–15 s Band Desktop clip and add its link here -->

Do not show or mention the experimental Band room adapter in the demo.

**If asked about the cost of the fix:** on the main set (thresholds tuned there) Hindsight's exact-cause answers fell from 13/15 to 6/15 and right escalation calls from 22/24 to 15/24. In 7 of the 9 lost cases the right past cause is still shown as the unconfirmed candidate. Confidently wrong stayed 0/24. In the 20-incident sequence Hindsight went from 20/20 to 17/20 right.

**If asked "isn't this just RAG?":** keyword search (BM25) was benchmarked on every set. On the held-out rewordings memory got 12/12 vs 9/12 and made the right escalation call 14/16 vs 10/16. On look-alike v2 BM25 scores the same as Hindsight (0/12 confidently wrong): the confirmation gate is in the shared policy, not in the retriever. Small sets: the intervals overlap.

**If asked about Groq:** the same runs with Groq ranking did not fix the look-alikes, and on one held-out rewording Groq put the generic "Provider rate limiting" above the remembered cause (Hindsight 11/12 with Groq vs 12/12 rules-only). The safety decisions do not depend on the model.

**If Groq rate-limits live:** the card flips to "Rules fallback · Groq HTTP 429 (retrying in Ns)". Say: "Deliberate. The safety policy and memory don't depend on the model." Identical requests come from the cache, so a rehearsed alert normally doesn't call Groq again.

**Do not claim:** that memory is never confidently wrong (it was, 2/16 on held-out before the fix; v2 was written by the same author as the fix, see EVALUATION.md), time-to-resolve reductions, real-log performance, or a live Band integration (see [BAND.md](BAND.md)).
