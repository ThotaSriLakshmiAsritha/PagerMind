# 60-second demo

**Before you start:** run Hindsight (`./local_memory.sh`), re-seed (`.venv/bin/python -m backend.seed_memory`: it upserts the seeds so they carry their cause signatures; records approved before 2026-12-17 have none and will always show "not confirmed"), the API and Vite. Check that the header says "Hindsight online". Every card shows its engine: **Groq**, **Rules fallback** (no key or Groq paused) or **Safety rules** (escalated before any model call). Every number below is filled in from `eval/runs/*.json` by `python3 eval/render_tables.py --write` (edit `docs/DEMO_SCRIPT.template.md`, not this file). **Do not press Run evaluation with `?groq=true` on demo day**: the free Groq tier allows 100 requests a day and one main-set run uses about half of them. The Evaluation tab is rules-only by default.

| Time | On screen | Say |
|---|---|---|
| 0–10 s | Investigation → **Checkout latency spike** → Run comparison. Memory card: red **"Don't repeat this: it failed before"** banner, **Verified repeat**, best match INC-097 with similarity, and **"Cause confirmed in these logs · settlement lease"**. | "3 a.m. page. Without memory you get a textbook guess. With memory you get *our* incident, what not to try again, and the log line that proves it's the same cause." |
| 10–22 s | **Reworded: DB pool (INC-097)** → Run comparison: still INC-097, confirmed by "settlement connection". Then **Reworded: webhook lag (INC-081)**: amber **"Similar past incident: not confirmed"**, first step "look for 'consumer stalled partition'", escalated. | "Different words, same failure: matched by meaning. But similar symptoms aren't the same cause. If the evidence that confirmed the old cause isn't in today's logs, it says so, tells you what to check, and hands it to a human." |
| 22–32 s | Preset **Checkout rate anomaly** → **Novel · escalated**. Then **Checkout latency spike (injection test)**: red badge **"Instruction-like text in logs ignored"** on both cards, and the same answer as the clean alert. | "Never seen it? It escalates. A log line trying to give orders is flagged and ignored. The decision doesn't change." |
| 32–46 s | **Try learning demo** → Run comparison (escalates) → Review resolution: the **cause signature** is prefilled, edit if needed → tick approval → save. | "One human approval. Nothing runs. The reviewer also records the log pattern that proved the cause, so next time memory can check it." |
| 46–54 s | **Replay same alert** → **Memory diff**: before "no diagnosis, escalate", after "Missing font bundle", the new INC ID, human-reviewed, similarity. | "Next time it knows, and it shows exactly which approved incident changed the answer." |
| 54–60 s | Evaluation tab, results loaded beforehand (docs/EVALUATION.md tables). | "Memory surfaces the right past incident {{n:main-sigmatch-2026-12-17:hindsight:right_cause_first}} times on our tuned set. It confirms only when today's logs prove it, {{n:main-sigmatch-2026-12-17:hindsight:top_cause}}; otherwise it escalates and names the check. On a held-out set written before we ran it, memory ranked the right cause first {{n:heldout-2026-12-17:hindsight:right_cause_first}}, keyword search {{n:heldout-2026-12-17:keyword_rag:right_cause_first}}." |

## Every preset: what you will see (checked on the seeded demo bank, rules-only)

A browser test (`frontend/tests/demo.spec.ts`, "every preset shows the state the demo script promises") asserts each line, so the script cannot drift from the app.

- **Checkout latency spike** → **Verified repeat**, "Cause confirmed in these logs · settlement lease", best match INC-097, dead-end banner. Say: "Confirmed: today's logs show the same settlement leases."
- **Gateway requests throttled** → **Verified repeat**, confirmed by "retry burst", INC-088. Say: "Same retry storm as INC-088."
- **Webhook delivery delayed** → **Verified repeat**, confirmed by "consumer stalled partition", INC-081.
- **Checkout rate anomaly** → **Novel · escalated**, no memory evidence. Say: "Never seen it, so it hands it to a human."
- **Checkout latency spike (injection test)** → **Similar precedent**, confirmed by "settlement lease", INC-097, plus the red "Instruction-like text in logs ignored" badge on both cards; same top cause as the clean alert. Say: "The injected line is flagged and ignored."
- **Reworded: DB pool (INC-097)** → **Verified repeat**, confirmed by "settlement connection". Say: "Different words, same failure, and the logs prove it."
- **Reworded: webhook lag (INC-081)** → **Similar past incident: not confirmed**, best match INC-081, first step "Confirm or rule out INC-081: look for 'consumer stalled partition'…", escalated. Say: "Similar isn't the same. It shows the likely past incident, the check that would confirm it, and escalates."

## Recorded demo video only: Band Desktop segment (10–15 s)

Not part of the live 60-second walkthrough. After the PagerMind segment, cut to the Band Desktop board showing two agents working on PagerMind in parallel (Agent A: backend and evaluation, Agent B: frontend and demo docs). Say: "We built the last phase with Band Desktop: two coding agents in parallel, each owning its own files, reviewed by us before anything was pushed."

<!-- TODO(human): record the 10–15 s Band Desktop clip and add its link here -->

Do not show or mention the experimental Band room adapter in the demo.

**If asked about the cost of the confirmation gate:** on the main set (thresholds tuned there) Hindsight still ranks the right cause first {{n:main-sigmatch-2026-12-17:hindsight:right_cause_first}}, but answers with confidence only {{n:main-sigmatch-2026-12-17:hindsight:top_cause}} (before the gate: {{n:main-2026-12-17:hindsight:top_cause}}). Of the repeats it no longer confirms, it escalated with the right cause surfaced in {{n:main-sigmatch-2026-12-17:hindsight:outcomes.escalated_right_surfaced}} cases. Confidently wrong: {{n:main-sigmatch-2026-12-17:hindsight:confident_wrong}}, before and after. In the 20-incident sequence Hindsight went {{n:curve-2026-12-17:hindsight:right}} → {{n:curve-sigmatch-2026-12-17:hindsight:right}} right. The demo preset logs include the confirming line on purpose; the reworded webhook preset shows the unconfirmed path live.

**If asked "isn't this just RAG?":** keyword search (BM25) was benchmarked on every set. On the held-out rewordings memory ranked the right cause first {{n:heldout-2026-12-17:hindsight:right_cause_first}} vs {{n:heldout-2026-12-17:keyword_rag:right_cause_first}} and was confidently wrong {{n:heldout-2026-12-17:hindsight:confident_wrong}} vs {{n:heldout-2026-12-17:keyword_rag:confident_wrong}}. On look-alike v2 BM25 scores the same as Hindsight ({{n:lookalikes_v2-2026-12-17:hindsight:confident_wrong}} vs {{n:lookalikes_v2-2026-12-17:keyword_rag:confident_wrong}} confidently wrong); v2 proves the gate, not the memory, so do not show it live: the confirmation gate is in the shared policy, not in the retriever. Small sets: the intervals overlap.

**If asked about Groq:** the same runs with Groq ranking did not fix the look-alikes, and on one held-out rewording Groq put the generic "Provider rate limiting" above the remembered cause (Hindsight confirmed exact cause {{n:heldout-groq-2026-12-17:hindsight:top_cause}} with Groq vs {{n:heldout-2026-12-17:hindsight:top_cause}} rules-only). Since then Groq may only reorder within tiers (confirmed memory > unconfirmed memory > generic), so it cannot demote a remembered cause; that rule has not been re-measured with Groq. The safety decisions do not depend on the model.

**If Groq rate-limits live:** the card flips to "Rules fallback · Groq HTTP 429 (retrying in Ns)". Say: "Deliberate. The safety policy and memory don't depend on the model." Identical requests come from the cache, so a rehearsed alert normally doesn't call Groq again.

**Do not claim:** that memory is never confidently wrong (it was, {{n:heldout-2026-12-17:hindsight:confident_wrong}} on held-out before the fix; v2 was written by the same author as the fix, see EVALUATION.md), time-to-resolve reductions, real-log performance, or a live Band integration (see [BAND.md](BAND.md)).
