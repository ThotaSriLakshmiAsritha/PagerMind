"""Run an evaluation from the command line and print the result as JSON.

    .venv/bin/python -m backend.run_eval main
    .venv/bin/python -m backend.run_eval heldout
    .venv/bin/python -m backend.run_eval curve
"""

import asyncio
import json
import sys

from .app.evaluation import evaluate, evaluate_learning_curve


async def run(which: str):
    if which == "curve":
        return await evaluate_learning_curve()
    return await evaluate(set_name=which)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "main"
    print(json.dumps(asyncio.run(run(which)), indent=2))
