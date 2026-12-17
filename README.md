# PagerMind

An on-call engineer investigates a fictional payment service. Groq ranks possible causes and selects safe diagnostic checks for the same alert with and without [Hindsight](https://hindsight.ai/oss/sdks/python). Inspect incident IDs and failed attempts, approve a fictional outcome, then repeat the alert. All inputs must be synthetic. There are no operational tools or automatic fixes.

## Install and run on Linux

Needs uv, CPython 3.12 and Node 24.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
npm ci --prefix frontend
./local_memory.sh                                   # terminal 1: Hindsight on :8888 (creates .hindsight-env)
.venv/bin/python -m backend.seed_memory             # once per bank
.venv/bin/python -m uvicorn backend.app.main:app --port 8000   # terminal 2
npm --prefix frontend run dev                       # terminal 3: http://127.0.0.1:5173
```

`local_memory.sh` preloads the system `libreadline` for the Hindsight process only. That avoids `sh: undefined symbol: rl_print_keybinding`, which happens when the readline bundled with embedded Postgres (`~/.pg0`) is older than the distro's. If it still happens (for example, no `ldconfig`), renaming `~/.pg0/installation/*/lib/libreadline.so.8` also works. Set `PAGERMIND_NO_READLINE_PRELOAD=1` to turn the preload off.

## Install once on Windows

Tested with uv, CPython 3.12, Node 24, npm and Chrome. Run PowerShell from the repository root. The local API and the Hindsight server use separate environments. Skip installation if they already exist here.

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt
uv venv --python 3.12 .hindsight-env
uv pip install --python .hindsight-env/Scripts/python.exe "hindsight-api-slim[local-onnx,embedded-db]==1.3.2" flashrank
npm.cmd ci --prefix frontend
```

## Enable Groq locally

The backend uses `openai/gpt-oss-120b`, listed in Groq's [production catalog](https://console.groq.com/docs/models) and [strict structured output documentation](https://console.groq.com/docs/structured-outputs). Both modes use the same model and schema. The existing HTTP client handles the request. No Groq SDK install is needed.

1. In the project root, run `if (!(Test-Path .env)) { Copy-Item .env.example .env }`. Open `.env` in a local editor and fill in the value after `GROQ_API_KEY=`. Keep this file private and ignored. Never put the key in a Vite variable, frontend, screenshot, chat or commit.
2. Start or restart FastAPI from a fresh terminal. Process environment variables take precedence over the file. Hindsight and Vite can keep running.
3. Open Investigation and click **Run comparison**. With the first preset and a seeded bank, look for **Groq · openai/gpt-oss-120b** and a log signal on each card. The app sends synthetic alerts and logs to Groq. The memory request also includes matching records, including reviewed outcomes. Use an approved demo key and invented data only. A comparison can consume two requests. Evaluation can consume up to 16.

Without a key, the same workflow runs with **Rules fallback** and real local recall. **Safety rules** means a deterministic escalation skipped generation. Loading the UI, checking health, seeding and recording a resolution do not invoke Groq.

## Run in three terminals

1. Start local Hindsight. Wait for application startup to complete. First boot downloads the public MiniLM embedding model and initializes a named embedded Postgres database. This [configuration](https://hindsight.ai/oss/developer/configuration) uses chunk retention, ONNX embeddings and reciprocal rank fusion. It needs no cloud account or generation key.

```powershell
powershell.exe -NoProfile -File .\local_memory.ps1
```

2. Preload and verify all four incident IDs, then start FastAPI. Seeding uses stable document IDs. It preserves approved reviews.

```powershell
.venv/Scripts/python.exe -m backend.seed_memory
.venv/Scripts/python.exe -m uvicorn backend.app.main:app --port 8000
```

3. Start React and open [PagerMind](http://127.0.0.1:5173/).

```powershell
npm.cmd --prefix frontend run dev
```

## Run on Linux or via Docker Compose

On Linux, use `./local_memory.sh`, `.venv/bin/python -m backend.seed_memory`, `.venv/bin/python -m uvicorn backend.app.main:app --port 8000`, and `npm --prefix frontend run dev`.

Or start Hindsight, FastAPI (with seeding), and Vite in one command:

```bash
docker compose up --build
```

## Built with Band Desktop

The organisers require [Band Desktop](https://www.band.ai), a control room for AI coding agents. We used it to run two coding agents in parallel on PagerMind's final development phase (backend/evaluation and frontend/demo docs), reviewed from the Band board. Details and the agent briefs: [BAND.md](docs/BAND.md#a-how-we-used-band-desktop-the-required-part).

<!-- TODO(human): add docs/assets/band-desktop-board.png and the recording link after running the agents in Band Desktop -->

An experimental Band room adapter exists, off by default and mock-tested only ([BAND.md section B](docs/BAND.md#b-experimental-pagermind-as-an-agent-in-a-band-room-optional)).

## Features

- **Live alert stream:** Fire normal or novel synthetic alerts (or toggle auto-stream via SSE `/api/stream/alerts`) and click **Investigate**.
- **Auto post-mortem & review queue:** Click **Resolve & auto post-mortem** after a comparison to synthesize a structured post-mortem draft (`POST /api/incidents/resolve`), then approve, edit, or reject it in **Memory bank**.
- **Hybrid reflect & Service Health Knowledge:** Bank mission, skeptical disposition, and safety directives are registered with Hindsight (`configure_bank`). Service mental models use Hindsight native `reflect`/mental models when configured and fall back to Groq or deterministic consolidation locally.
- **Evaluation:** **Run evaluation** compares no memory, BM25 keyword RAG and Hindsight on 24 frozen cases. **Run held-out set** runs 16 cases that were never used for tuning. **Run look-alike v2** runs the 12-case test of the cause-signature fix. **Run 20-incident curve** replays 20 incidents in order. Every run uses a fresh bank, and every count has a 95% interval. UI runs are rules-only (Groq's free tier allows 100 requests a day). See [EVALUATION](docs/EVALUATION.md) for rules-only and Groq results side by side. From the command line: `.venv/bin/python -m backend.run_eval main|heldout|lookalikes_v2|curve`.
- **Try a reworded alert:** type your own wording, or use the two one-click rewordings. The memory card shows the best-matching incident and its similarity.
- **Failed-fix banner and evidence tiers:** a red banner lists recorded attempts that did not work. Badges show Verified repeat, Similar precedent, Novel or Conflict.
- **Memory diff:** after you approve and replay, a panel computed by `POST /api/memory/diff` shows what changed and which approved incident caused it.
- **Labelled guesses for new alerts:** with a Groq key, an alert with no memory evidence can get up to two guesses marked **UNVERIFIED**. Each must quote a log line verbatim. Escalation stays on, and a denylist rejects any suggestion containing an operational verb.
- **Band bridge (off by default):** see [BAND.md](docs/BAND.md). It has been tested against a mock only.

Press Ctrl+C in each terminal to stop. Keep all servers on loopback. This single-user demo has no authentication. Only enter invented alerts, logs and outcomes. The approval checkbox records a human assertion in the simulation.

## Show learning in one minute

Open **Try learning demo** in Investigation. Run the fictional receipt alert. Review the supplied sample findings, edit them if needed, then check approval and save. Click **Replay same alert**. The before/after panel checks whether the new Hindsight response actually cites the saved incident ID. Compare the baseline below and inspect the evidence. Choose **New trace** for another rehearsal without clearing the bank. Each approved rehearsal adds a synthetic record.

The timeline shows recent records from the bank recall query. Open a card to inspect the symptoms and historical actions. **Load this alert** places the original alert and logs into the custom form for a manual comparison. That demonstrates a recurrence of a known alert. The guided demo demonstrates retaining a new one.

## Optional NLI verifier (experimental)

`PAGERMIND_VERIFIER_MODE=nli` replaces the cause-signature matcher with a line-level NLI check (default `lexical`, unchanged). Download the pinned model once (about 87 MB, needs network once): `.venv/bin/python -m backend.fetch_nli_model`. It goes to `.cache/nli/<revision>/` (or `$PAGERMIND_NLI_DIR`); at runtime nothing is downloaded, and if the model is missing every check is UNCONFIRMED and a warning is logged. Results and the promotion decision: [NLI_VERIFIER](docs/NLI_VERIFIER.md).

## Environment

Defaults work without a file. To override, copy `.env.example` to `.env` and restart FastAPI. `HINDSIGHT_BASE_URL` defaults to http://127.0.0.1:8888, `HINDSIGHT_BANK_ID` to `pagermind-payment-service`, and `HINDSIGHT_API_KEY` is empty for local use. Keep secrets server-side. To rehearse from scratch, use a fresh demo bank ID and seed it. Use a dedicated synthetic instance only.

## Verify

```powershell
.venv/Scripts/python.exe -m pytest -q backend/tests
npm.cmd --prefix frontend run build
```

Python tests isolate Groq using a mock transport or missing key. The optional Python integration test writes two synthetic documents into a new local Hindsight test bank. For Chrome tests, leave local Hindsight running on port 8888. Playwright launches its own API and Vite on 8077 and 5187. It disables Groq, seeds a separate local bank, saves a fictional review and checks recall. Test banks persist, and screenshots go to `.local`. The normal app and demo bank can stay online.

```powershell
$env:PAGERMIND_LIVE_TEST = '1'
.venv/Scripts/python.exe -m pytest -q backend/tests
npm.cmd --prefix frontend run test:demo
```

## Troubleshooting

- For Rules fallback, check the displayed reason. For a missing key, check the root file and restart the API. For HTTP 401/403 check key and model permissions, and for 429 wait for the limit to reset. Invalid or timed-out completions leave the original rules intact. Each new comparison starts a fresh attempt.

- If the Python launcher points to an old interpreter, use the explicit environment paths above.
- If Hindsight appears offline, check its startup logs and [health](http://127.0.0.1:8888/health), then rerun seeding. A missing bank may reject recall until its first write. A failed recall leaves only the baseline available. For an empty response check the bank ID and tag. The local launcher needs network access for the initial model download.
- If no alerts appear, check [FastAPI](http://127.0.0.1:8000/docs) and the Vite proxy on 5173. Stop a conflicting local service before restarting.
- If scores change after a review, inspect the evidence. Measurements use the current bank.

## Hackathon handoff

See the [60-second script](docs/DEMO_SCRIPT.md), [memory and architecture](docs/ARCHITECTURE.md), [evaluation](docs/EVALUATION.md), [API](docs/API.md), [data model](docs/DATA_MODEL.md), [Band](docs/BAND.md), [requirements](docs/PRD.md) and [open questions](docs/OPEN_QUESTIONS.md). Prepare the GitHub repository, live walkthrough, demo recording and memory explanation. Each participant also owes an article, social post and video under the missing guide. Band remains an organizer requirement: the bridge exists behind a flag, but has not been run live (see docs/BAND.md).
