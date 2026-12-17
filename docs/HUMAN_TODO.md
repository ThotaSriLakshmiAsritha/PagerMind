# Human to-do (in order)

These are things only a person can do. Agents must not install Band Desktop, create Band accounts or keys, or push.

1. **Download Band Desktop** from https://www.band.ai ("Free Download") and confirm it runs on your OS. If it does not, use a teammate's machine.
2. **Connect your coding agent(s)** (Claude Code and/or Codex) to Band Desktop. Keep any Band key or `agent_config.yaml` outside the repository folder, so an agent cannot read it and repeat it into a room.
3. **Before Agent A starts (optional):** put a fresh Groq key in `.env` (`GROQ_API_KEY=…`, then `chmod 600 .env`). Rotate the old key: it was pasted into a chat. The agents are told not to spend Groq quota, but the live test and A4's warm-up need a key.
4. **Create two agents** in Band Desktop and give them `docs/agent-briefs/AGENT_A.md` and `docs/agent-briefs/AGENT_B.md`, pasted whole.
5. **While they work:** take a screenshot of the Band board with both agents active and save it as `docs/assets/band-desktop-board.png` (only the Band board, nothing else). Record a 10–15 s clip for the demo video.
6. **Review both agents' commits** (`git log --oneline demo-prep`, `git show <hash>`), check neither touched the other's files, run the full suite (`.venv/bin/python -m pytest -q backend/tests`, then `cd frontend && npm run build && npm run test:demo`), then push `demo-prep`.
7. **Replace every `TODO(human)` placeholder:**
   - `README.md` ("Built with Band Desktop": screenshot and recording link)
   - `docs/BAND.md` (section A: screenshot and recording link)
   - `docs/DEMO_SCRIPT.md` (Band Desktop video segment: clip link)
8. **Tell your teammate** the branch is updated.

## Demo morning

1. Start Hindsight (`./local_memory.sh`), then re-seed: `.venv/bin/python -m backend.seed_memory`. Records approved before 2026-12-17 have no cause signature and will always show "not confirmed".
2. With the API running, warm the Groq cache: `.venv/bin/python -m backend.warm_demo`. It sends the 5 presets and 2 rewordings once and prints the Groq calls it spent (11 in the mocked test; the real count depends on how many answers escalate, and a second run while the server keeps running spends 0) and the requests left today. Restarting the API empties the cache.
3. Do one practice approval and check the cause signature is prefilled, then re-seed again so the bank starts clean.
4. Keep Evaluation-tab runs rules-only (the default). Never use `?groq=true` on demo day.
