# Agent B brief: frontend and demo docs

You are Agent B. You work in parallel with Agent A (backend and evaluation) on the PagerMind repository. This brief is all the context you have.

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

You own: `frontend/` (including `frontend/tests/demo.spec.ts`), `docs/DEMO_SCRIPT.md`, `README.md`. You may append to `docs/agent-briefs/REQUESTS_FOR_A.md`.

Do NOT touch: anything in `backend/`, `eval/`, `docs/EVALUATION.md`, `docs/BAND.md`, `docs/HUMAN_TODO.md`, `docs/agent-briefs/AGENT_*.md`. Do not run evaluations.

## Tasks (in this order)

### B1. Two-number reporting on the Evaluation screen
In `frontend/src/Scoreboard.tsx` and `frontend/src/api.ts`, show "Confirmed exact cause" (`top_cause`) and "Right cause ranked #1 (confirmed or not)" (`right_cause_first`, contract item 1) side by side for every system, with the denominator note under the table. If `right_cause_first` is missing (older backend), show "n/a", never crash. Add one line of framing above the tables: memory surfaces the right past incident; it confirms only when today's logs prove it, otherwise it escalates with the confirming check.
Done when: a Playwright test that mocks `/api/evaluation` with `page.route` checks both numbers render, and another checks the "n/a" case; `npm run build` is clean.

### B2. Demo script framing
Update `docs/DEMO_SCRIPT.md` (and the evaluation line in `README.md` if needed) to the two-number framing: "memory surfaces the right past incident N/15; it confirms only when today's logs prove it, otherwise it escalates with the confirming check". Take N and every other number only from `docs/EVALUATION.md` after Agent A's A1 commit lands. Until then write `N/15 (TODO: from EVALUATION.md)`, never a guess. Do not feature the look-alike v2 table in the live demo: it proves the confirmation gate, not memory.
Done when: no number in DEMO_SCRIPT is missing from EVALUATION.md, and no placeholder `TODO: from EVALUATION.md` is left once A1 has landed.

### B3. Check every reworded preset
For each one-click rewording in `frontend/src/main.tsx` (`REWORDINGS`) and each demo preset, run it in the app against the seeded demo bank (`.venv/bin/python -m backend.seed_memory` first) and record whether the memory card shows "confirmed" ("Cause confirmed in these logs") or "Similar past incident: not confirmed". In DEMO_SCRIPT, say exactly what the presenter should expect on screen and say at that moment. Do this **after** Agent A's A3 commit (signature matching) has landed, because A3 can change these outcomes; check `git log` for it first, and if it has not landed, do B1 and B2 and come back. If a preset gives an awkward result, do not change backend data; write it in `REQUESTS_FOR_A.md`.
Done when: DEMO_SCRIPT has one line per preset with the observed state, and a Playwright test asserts each observed state so the script cannot silently drift.

## What to report at the end
The commits you made (hash and message), the observed state for every preset (confirmed / not confirmed, with the confirming pattern or the suggested check), any requests you wrote for Agent A, and anything you could not finish.
