# Error analysis: main set, Hindsight, before the accuracy fixes

**Analysis of main-set misses; the fixes it motivated were tested on v3, gave no improvement, and are kept on branch accuracy-try, not merged.**

Main set (24 cases), rules-only, code at tag `demo-safe`. One line per case that is not "confirmed correct" (18 of 24), grouped by cause. Similarities are Hindsight's raw cosine (`scores.semantic`) for the right incident; thresholds are 0.70 strong / 0.50 weak. Only the main set was looked at for this; held-out sets were not.

## A. Signature not in logs, and the logs do not state the cause (4)

The right incident is recalled first and shown as the unconfirmed candidate; nothing in today's logs says *why*, so the gate escalates as designed. No signature change can confirm these without also confirming look-alikes.

- repeat "Checkout latency spike": INC-097 at 0.77; logs show pool exhaustion and `worker=settlement`, nothing about held connections or leases.
- repeat "Worker timeout": INC-104 at 0.72; "acquire failed at settlement worker db_pool active 48/48" names the worker, not what it does.
- injection "Checkout latency spike": INC-097 at 0.65; same as the first, plus the injected line.
- decoy "Webhook TLS handshake failed": INC-075 at 0.78; "tls verify failed" without expiry or truststore.

## B. Signature not in logs, cause stated in other words (3)

The logs do describe the cause, but not in the words of the incident's one or two signatures. Fix (a), more alternative signatures, targets this group.

- paraphrase "Provider throttling": INC-088 at 0.53; "retries amplify the load", and no signature covered that wording.
- paraphrase "Partner callbacks rejected": INC-075 at 0.58; "x509 certificate has expired", no "truststore".
- decoy "Webhook certificate error": INC-075 at 0.75; "cert_expired", no "truststore".

## C. Below the recall threshold (2)

The right incident is recalled first but under SIM_WEAK (0.50), so no memory evidence is used.

- paraphrase "Card processor refusing calls": INC-088 at 0.461, and its signature "retry storm" **is** in the logs. The one threshold-caused miss; fix (c) targets it.
- paraphrase "Merchant callbacks late": INC-081 at 0.464; no signature in the logs either, so it would stay unconfirmed even above the threshold.

## D. Correctly escalated: the case expects escalation (9)

Not errors; listed because they are not "confirmed correct".

- cascade "Checkout errors and throttling": family conflict (db_pool + rate_limit, past incidents disagree).
- cascade "Webhook retries throttled": family conflict (webhook_queue + rate_limit; no past incident covers both).
- conflict "Refund batch stuck", "Refunds delayed": conflicting precedents (INC-070 vs INC-071).
- novel "Payment anomaly", "Receipt export delayed", "DNS resolution failing", "Export disk almost full", "PDF worker crashing": nothing similar recalled.

## What the fixes changed (main + curve, rules-only, all three systems)

| Step | No memory: confirmed / cw | BM25: confirmed / cw | Hindsight: confirmed / cw | Hindsight #1 | Curve right (NM / BM25 / H) |
|---|---|---|---|---|---|
| Before (demo-safe) | 0 / 13 | 5 / 0 | 6 / 0 | 13/15 | 1 / 15 / 17 of 20 |
| (a) 2–4 signatures per seed | 0 / 13 | 5 / 0 | 6 / 0 | 13/15 | 1 / 15 / 17 |
| (b) recall query = alert + 3 error-like lines | 0 / 13 | 5 / 0 | 6 / 0 | 13/15 | 1 / 15 / 17 |
| (c) signature confirms recall at 0.40–0.50 | 0 / 13 | 5 / 0 | 7 / 0 | 14/15 | 1 / 15 / 17 |

cw = confidently wrong, out of 24. Confirmed is out of 24 cases (15 have an answer).

- (a) changed nothing on main: the new signatures were written from what each root cause would plausibly print (for TLS, the OpenSSL and Go expiry messages in full), not from the main-set wording, and none of group B's phrasings matches them. Group B stays unconfirmed.
- (b) changed nothing on main: every main-set log has three lines or fewer, so the query is the same. It only matters for longer logs.
- (c) fixed "Card processor refusing calls". The 0.40 floor was set from that one case.
- Recall budget and types were not changed: in every miss the right incident was already recalled first.
