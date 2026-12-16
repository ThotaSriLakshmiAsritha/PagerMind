"""Separate, key-free API for Playwright. Never run against the demo bank."""

import asyncio
import os

import uvicorn


def main():
    if not os.getenv("HINDSIGHT_BANK_ID", "").startswith("pagermind-browser-"):
        raise RuntimeError("An isolated browser test bank is required.")
    os.environ.update(
        GROQ_API_KEY="",
        HINDSIGHT_API_KEY="",
        HINDSIGHT_BASE_URL="http://127.0.0.1:8888",
        PYTHON_DOTENV_DISABLED="1",
    )
    from backend.seed_memory import seed

    asyncio.run(seed())
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8077)


if __name__ == "__main__":
    main()
