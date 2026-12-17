"""Run an evaluation from the command line and print the result as JSON.

    .venv/bin/python -m backend.run_eval main
    .venv/bin/python -m backend.run_eval heldout
    .venv/bin/python -m backend.run_eval lookalikes_v2
    .venv/bin/python -m backend.run_eval curve

With GROQ_API_KEY set, eligible answers go to Groq. Raw Groq replies are cached
in .cache/groq-eval.json (gitignored) so an interrupted run resumes without
spending the daily quota twice, and short per-minute 429s are waited out.
Run rules-only with an empty key:  env GROQ_API_KEY= .venv/bin/python -m ...
"""

import asyncio
import json
import os
import sys
from pathlib import Path

from .app.evaluation import evaluate, evaluate_learning_curve
from .app.groq_adapter import GroqTriage


async def run(which: str):
    if which == "curve":
        return await evaluate_learning_curve()
    return await evaluate(set_name=which, triage=GroqTriage(wait_on_rate_limit=65))


if __name__ == "__main__":
    os.environ.setdefault(
        "PAGERMIND_GROQ_CACHE", str(Path(__file__).resolve().parents[1] / ".cache" / "groq-eval.json")
    )
    which = sys.argv[1] if len(sys.argv) > 1 else "main"
    print(json.dumps(asyncio.run(run(which)), indent=2))
