"""Demo morning: send every demo preset and one-click rewording through the
running API once, so Groq's answers are in the server's cache before judges
watch. Prints how many Groq calls it spent (real replies, not cache hits).

    .venv/bin/python -m backend.warm_demo            # API on http://127.0.0.1:8000
    .venv/bin/python -m backend.warm_demo http://127.0.0.1:8000

Run it after re-seeding. Each run of the full list costs at most two Groq
requests per alert (baseline and memory cards); a second run costs 0.
"""

import sys

import httpx2

from .app.synthetic_data import ALERTS, REWORDINGS


def demo_inputs() -> list[dict]:
    return [{"alert": a["alert"], "logs": a["logs"]} for a in ALERTS] + [
        {"alert": r["alert"], "logs": r["logs"]} for r in REWORDINGS
    ]


def warm(client) -> dict:
    """client: anything with .get/.post returning responses with .json()."""
    before = client.get("/api/health").json()["groq"]
    lines = []
    for item in demo_inputs():
        data = client.post("/api/analyze", json=item).json()
        engines = "/".join(data[k]["engine"] for k in ("baseline", "memory") if data.get(k))
        lines.append(f"{item['alert'][:48]:48}  {engines}")
    after = client.get("/api/health").json()["groq"]
    return {
        "lines": lines,
        "spent": after["replies"] - before["replies"],
        "key_set": after["key_set"],
        "remaining_requests": after["remaining_requests"],
    }


def main(base: str = "http://127.0.0.1:8000"):
    with httpx2.Client(base_url=base, timeout=60, trust_env=False) as client:
        out = warm(client)
    print("\n".join(out["lines"]))
    if not out["key_set"]:
        print("No GROQ_API_KEY on the server: nothing to warm (rules only).")
    print(f"Groq calls spent: {out['spent']}")
    if out["remaining_requests"] is not None:
        print(f"Groq requests left today (last reply): {out['remaining_requests']}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
