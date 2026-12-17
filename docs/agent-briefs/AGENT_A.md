# Agent A brief: backend and evaluation

You are Agent A. You work in parallel with Agent B (frontend and demo docs) on the PagerMind repository. This brief is all the context you have.

## Project summary

PagerMind is a hackathon demo: an incident-triage assistant for an invented payment service. It compares a no-memory diagnosis with one that recalls approved past incidents from Hindsight (local server on :8888), optionally ranked by Groq (`openai/gpt-oss-120b`). Backend: FastAPI in `backend/app/`. Frontend: React + Vite in `frontend/src/`. All data is synthetic.

Safety guarantees you must keep:
- No tool execution and no auto-remediation, ever. Output is ranked hypotheses plus read-only checks.
- `approval_required` is always `true`. Nothing is stored in memory without a human approval.
- Fail closed: an invalid or unsafe model reply falls back to the deterministic rules.
- Escalate on novel, conflicting or unconfirmed evidence. Instruction-like log text is shown as a badge and ignored; it never changes the decision.
- Memory answers with confidence only when the matched incident's `cause_signature` appears in today's logs. Otherwise the card says "Similar past incident: not confirmed", names the confirming check and escalates.

## Ground rules

- Work on branch `demo-prep`. Never commit to or push `main`. No merges, no PRs, **no push** (the human pushes).
- One commit per task, with a clear message. Before every commit run the full suite and only commit when all of it is green:
  - `.venv/bin/python -m pytest -q backend/tests`
  - `cd frontend && npm run build && npm run test:demo` (Playwright; needs Hindsight running: `./local_memory.sh`)
- Another agent works in the same repository at the same time. Commit only your own files: `git add <your paths>` then `git commit`. If git reports `index.lock`, wait a few seconds and retry. Never `git add -A`, `git stash`, `git reset` or `git checkout` files you do not own.
- Never commit secrets, `.env`, `.local/`, `.cache/`, Hindsight data or screenshots.
- No invented numbers. Every number in docs comes from a run file in `eval/runs/` via `python3 eval/render_tables.py`.
- **Do not spend Groq quota.** The free tier allows 100 requests a day. Run evaluations rules-only: `env GROQ_API_KEY= .venv/bin/python -m backend.run_eval <set>`. Test anything that talks to Groq with a mock transport.
- Do not re-run or tune on `eval/heldout.json` or `eval/heldout_lookalikes_v2.json`.

## Shared API contract (both agents build against this)

Agent A implements it; Agent B builds the UI against it, mocking it with Playwright `page.route` until A's commit lands.

1. Evaluation summary, per system (`GET /api/evaluation?set=main|heldout|lookalikes_v2`, `response.systems[<system>]`), a new key next to `top_cause`:
   ```json
   "right_cause_first": {"passed": 13, "total": 15, "ci95": [62, 96]}
   ```
   Meaning: "Right cause ranked #1 (confirmed or not)": the top hypothesis equals the approved cause, whether or not the answer escalated. Same denominator as `top_cause`. `top_cause` keeps its meaning and is shown as "Confirmed exact cause". `response.denominators.right_cause_first` holds the explanation string.
2. Analyze result (`POST /api/analyze`, each of `baseline` / `memory`): unchanged fields you can rely on:
   ```json
   {"evidence_tier": "verified_repeat" | "similar_precedent" | "unconfirmed" | "novel" | "conflict" | "generic",
    "confirmed_by": "settlement lease" | null,
    "instruction_lines": 0,
    "escalation": true,
    "hypotheses": ["Settlement worker holds idle connections", "..."],
    "next_steps": ["Confirm or rule out INC-097: look for 'settlement lease' or 'settlement connection' in the logs or a fresh trace.", "..."],
    "evidence": [{"incident_id": "INC-097", "similarity": 0.73, "cause_signature": ["settlement lease", "settlement connection"]}]}
   ```
3. Agent B never edits backend files. If B needs a backend change, B appends it to `docs/agent-briefs/REQUESTS_FOR_A.md` (what, why, the exact field and an example) and Agent A picks it up.

## How to start

1. `git pull` (or check you are on the latest `demo-prep`: `git log --oneline -1`).
2. Run the full suite once (commands above) and confirm a green baseline before changing anything. If it is not green, stop and report.

## Your files

You own: `backend/` (code, `run_eval.py`, `seed_memory.py`, new `warm_demo.py`), `backend/tests/`, `eval/` (including `eval/render_tables.py` and `eval/runs/`), `docs/EVALUATION.md`, `docs/agent-briefs/REQUESTS_FOR_A.md` (you read it and mark items done).

Do NOT touch: `frontend/` (all of it, including Playwright tests), `docs/DEMO_SCRIPT.md`, `README.md`, `docs/BAND.md`, `docs/HUMAN_TODO.md`, `docs/agent-briefs/AGENT_*.md`.

## Tasks (in this order)

### A1. Two-number reporting
Add `right_cause_first` (contract item 1) to `summarize()` in `backend/app/evaluation.py` and to `backend/app/denominators.py`. In `eval/render_tables.py`, show "Confirmed exact cause" (`top_cause`) and "Right cause ranked #1 (confirmed or not)" side by side for every system and every set. Saved runs already store each row's `top` and `expected`, so compute the new number from the saved runs: **no new eval runs for this task.** Regenerate the tables in `docs/EVALUATION.md`. Lead the framing with: memory surfaces the right past incident N/15; it confirms only when today's logs prove it, otherwise it escalates with the confirming check.
Done when: the API returns `right_cause_first` for every system; `python3 eval/render_tables.py` prints both numbers for main, held-out, v2 and their Groq runs; a test checks the new metric against every saved run; EVALUATION.md is regenerated.

### A2. Groq tiering
In `backend/app/groq_adapter.py`, split the candidate hypotheses server-side into tiers: (1) log-confirmed memory cause, (2) unconfirmed memory cause, (3) generic family cause. Groq may reorder only within a tier. After validation, any reply that crosses tiers is re-sorted into tier order (stable within each tier). The motivation: on the held-out run Groq put the generic "Provider rate limiting" above the remembered "Unbounded gateway retries" (see `eval/runs/heldout-groq-2026-12-17.json`, case "Spike of throttled card auths"). In EVALUATION.md, note that this rule was motivated by that held-out Groq result, so the held-out Groq numbers are no longer a blind test of it. **Do not re-run any eval with Groq.**
Done when: unit tests with a mock transport cover (a) a reply inside tiers is kept as is, (b) a reply that ranks a generic cause above a memory cause is re-sorted, (c) a confirmed cause stays above an unconfirmed one, (d) a regression test built from the captured "Spike of throttled card auths" case.

### A3. Signature matching (tune on the MAIN set only)
In `backend/app/service.py` (`signature_hit`), a `cause_signature` pattern matches when its key tokens appear in one normalized log line, ignoring stopwords, timestamps, IDs and numbers other than 4xx/5xx status codes. Tune only by looking at the main set. Then re-run the MAIN set and the learning curve rules-only, saving new run files (e.g. `eval/runs/main-sigmatch-<date>.json`, `eval/runs/curve-sigmatch-<date>.json`; never overwrite existing runs), and report before and after for all three systems, including BM25 on the curve. **Do not re-run held-out or v2.**
Done when: unit tests cover stopwords, timestamps, IDs and status codes; the two new runs are committed; EVALUATION.md has before/after tables for all three systems on main and on the curve.

### A4. Demo cache warm-up
Add `backend/warm_demo.py`: send each demo preset (`backend/app/synthetic_data.py` `ALERTS`) and each one-click rewording (listed in `frontend/src/main.tsx` `REWORDINGS`; read it, do not edit it) through `POST /api/analyze` once, so the Groq answers are cached, and print how many Groq calls it spent (count real HTTP replies, not cache hits). Run as `.venv/bin/python -m backend.warm_demo`. **Do not run it against live Groq** (it is a demo-morning step for the human); test it with a mock transport.
Done when: a test shows the first run spends N calls and an immediate second run spends 0; the script prints the count.

## What to report at the end
The commits you made (hash and message), the new tables (paste them), before/after numbers for A3, how many Groq calls `warm_demo` would spend per run in the test, anything in `REQUESTS_FOR_A.md` you did or declined, and anything you could not finish.
