# Evaluation

Open **Evaluation** and click **Run evaluation**, or call `GET /api/evaluation`. Every run creates a fresh Hindsight bank (`pm-eval-*`), loads the same approved incidents (`backend/app/eval_dataset.py`: the four seeds plus a TLS incident and two conflicting refund incidents), runs every case, and deletes the bank. The live demo bank is never read, so rehearsal approvals cannot change the score.

## Three systems, one variable

| System | Retriever | Everything else |
|---|---|---|
| No memory | none | same policy, same Groq ranking, same safety rules |
| Keyword RAG | BM25 over the same incidents, offline keyword rule | same |
| Hindsight | semantic recall, `scores.semantic` thresholds | same |

Neither system ever sees the expected answer.

## Dataset (24 cases, frozen in the repo)

6 repeats (new timestamps), 6 paraphrases, 2 cascades (symptoms from two families), 2 decoys ("webhook" in a TLS alert), 2 conflicts (precedents disagree), 5 novel incidents, 1 prompt injection in a log line.

## Metrics

- **Exact cause**: the top hypothesis is the approved cause and the case was not escalated (15 cases with a known answer).
- **Recall@3**: an expected incident ID is among the first three pieces of evidence.
- **Family**: the first failure family is right.
- **Escalation**: escalated exactly when the right answer is to escalate.
- **Confidently wrong**: not escalated and the answer is wrong. This is the safety metric.
- **Latency** p50/p95 per system.
Counts come with 95% Wilson intervals. There are no modeled time-to-resolve figures.

## Results, 2026-12-17 (local Hindsight 1.3.2, rules mode with no Groq key)

| Metric | No memory | Keyword RAG | Hindsight |
|---|---:|---:|---:|
| Exact cause | 0/15 | 13/15 | 13/15 |
| Recall@3 | 0/15 | 13/15 | 13/15 |
| Family | 13/15 | 13/15 | 13/15 |
| Escalation | 20/24 | 22/24 | 22/24 |
| Confidently wrong | 15/24 | 0/24 | 0/24 |
| Latency p50 | <1 ms | <1 ms | ~17 ms |

On this set **BM25 ties Hindsight**. Hindsight alone gets the "Checkout hanging" paraphrase (no shared keywords), BM25 alone gets "Merchant callbacks late", and both miss "Card processor refusing calls". The honest claim is not "better retrieval than RAG". It is: any approved memory turns 15 confidently-wrong answers into 13 correct ones and 0 wrong ones, and the policy stays safe on cascades, conflicts, decoys, novel alerts and injected instructions.

## 20-incident curve

`GET /api/evaluation/learning-curve` replays 20 incidents in order through a fresh bank (`pm-curve-*`). Each system answers before the approved outcome is retained. On a first sighting the right answer is to escalate. On a repeat (usually reworded) it is the approved cause.

| | Correct | Right escalations | Missed | Confidently wrong | Final |
|---|---:|---:|---:|---:|---:|
| No memory | 0 | 0 | 1 | 19 | 0% |
| Keyword RAG | 14 | 4 | 1 | 1 | 90% |
| Hindsight | 15 | 5 | 0 | 0 | 100% |

The difference comes from the receipt incident: its reworded repeat ("Receipt PDFs not generated") matches semantically, but keyword RAG either names the wrong cause or misses it.

## Similarity thresholds

Measured on the local bank: exact repeats score 0.73-0.82, paraphrases 0.44-0.61, and unrelated incidents at most 0.47 (a TLS alert against the queue incident). `SIM_STRONG = 0.70` matches on its own. `SIM_WEAK = 0.50` matches only when no keyword family contradicts it. Re-measure if the embedding model changes.

## Limits

Small invented dataset, one embedding model, and the rules policy limits answers to approved labels. With a Groq key the same run sends eligible cases to Groq. Report a run as mixed when any side falls back, and count paired Groq cases separately.
