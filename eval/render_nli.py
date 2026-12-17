"""Render docs/NLI_VERIFIER.md from docs/NLI_VERIFIER.template.md and eval/runs/nli/*.

    python3 eval/render_nli.py          # print
    python3 eval/render_nli.py --write  # write docs/NLI_VERIFIER.md
Every number in that doc comes from a saved run through this script.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.denominators import BUCKETS, outcome_breakdown  # noqa: E402

RUNS = ROOT / "eval" / "runs" / "nli"
SYSTEMS = (("no_memory", "No memory"), ("keyword_rag", "BM25"), ("hindsight", "Hindsight"))
SETS = (("v4", "v4 (blind, 12)"), ("heldout_v3", "v3 (not fully blind, 15)"), ("lookalikes_v2", "v2 (not fully blind, 12)"))
CONFIGS = (("A", "A: lexical (demo-safe)"), ("B", "B: nli, no disconfirming, floor 0.50"),
           ("C", "C: nli + disconfirming, floor 0.50"), ("D", "D: nli + disconfirming, floor 0.38"))


def wilson(p, n):
    import math

    if not n:
        return "n/a"
    z, ph = 1.96, p / n
    c = (ph + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{round(max(0, c - h) * 100)}–{round(min(1, c + h) * 100)}%"


def load(name):
    run = json.loads((RUNS / name).read_text())
    if run.get("cases") and run.get("systems"):
        for s, _ in SYSTEMS:
            run["systems"][s]["outcomes"] = outcome_breakdown(run["cases"], s)
    return run


def frac(x):
    return f'{x["passed"]}/{x["total"]}'


def grid():
    out = ["| Config | entail | contra | Confirmed correct | Escalated, right cause surfaced | Correctly escalated | Escalated, not surfaced | Confidently wrong | Right cause #1 |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    a = load("A-main.json")["systems"]["hindsight"]
    out.append(_grid_row("A (lexical)", "–", "–", a))
    for cfg in "BCD":
        for e in ("0.5", "0.65", "0.8"):
            for c in ("0.4", "0.5", "0.6"):
                out.append(_grid_row(cfg, e, c, load(f"{cfg}-main-e{e}-c{c}.json")["systems"]["hindsight"]))
    return "\n".join(out)


def _grid_row(cfg, e, c, h):
    o = h["outcomes"]
    return (f"| {cfg} | {e} | {c} | " + " | ".join(f"{o[k]}/{o['total']}" for k, _ in BUCKETS)
            + f" | {frac(h['right_cause_first'])} |")


def ablation():
    files = {"A": ("A-main.json", "A-curve.json")}
    for cfg in "BCD":
        files[cfg] = (f"{cfg}-main-e0.65-c0.5.json", f"{cfg}-curve-e0.65-c0.5.json")
    head = "| Config | " + " | ".join(f"{l}: confirmed / confidently wrong (main, 24)" for _, l in SYSTEMS) + \
        " | Hindsight right cause #1 | Curve right (NM / BM25 / H, 20) |"
    out = [head, "|---|---:|---:|---:|---:|---:|"]
    for cfg, label in CONFIGS:
        m, c = load(files[cfg][0]), load(files[cfg][1])
        cells = [f'{m["systems"][s]["outcomes"]["confirmed_correct"]} / {m["systems"][s]["outcomes"]["confident_wrong"]}' for s, _ in SYSTEMS]
        curve = " / ".join(str(c["systems"][s]["right"]) for s, _ in SYSTEMS)
        out.append(f"| {label} | " + " | ".join(cells) + f' | {frac(m["systems"]["hindsight"]["right_cause_first"])} | {curve} |')
    return "\n".join(out)


def heldout(set_name):
    a, c = load(f"A-{set_name}.json"), load(f"C-{set_name}.json")
    cols = [(s, l, tag, r) for s, l in SYSTEMS for tag, r in (("lexical", a), ("nli", c))]
    out = ["| Outcome | " + " | ".join(f"{l} {tag}" for _, l, tag, _ in cols) + " |", "|---|" + "---:|" * len(cols)]
    first = [f'{frac(r["systems"][s]["right_cause_first"])}' for s, _, _, r in cols]
    out.append("| Right cause #1 | " + " | ".join(first) + " |")
    for key, label in BUCKETS:
        cells = []
        for s, _, _, r in cols:
            o = r["systems"][s]["outcomes"]
            cells.append(f'{o[key]}/{o["total"]} ({wilson(o[key], o["total"])})')
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def changed_cases(set_name):
    from backend.app.denominators import bucket

    a, c = load(f"A-{set_name}.json"), load(f"C-{set_name}.json")
    rows = []
    for x, y in zip(a["cases"], c["cases"]):
        ba, bc = bucket(x["hindsight"], x["expected"]), bucket(y["hindsight"], y["expected"])
        if ba != bc:
            rows.append(f'- "{x["alert"]}" ({x["kind"]}): {ba.replace("_", " ")} → {bc.replace("_", " ")}')
    return "\n".join(rows) or "- none"


def latency(name):
    d = json.loads((RUNS / name).read_text())
    return f'p50 {d["p50_ms"]} ms, p95 {d["p95_ms"]} ms (n={d["n"]})'


def line_scores():
    d = json.loads((RUNS / "main-line-scores.json").read_text())["cases"]
    hi = [c for c in d if c["max_contradiction"] >= 0.9]
    ent = [c for c in d if c["max_entailment"] >= 0.65]
    lo, top = min(c["max_contradiction"] for c in hi), max(c["max_contradiction"] for c in hi)
    return (f"in {len(hi)} of the {len(d)} main cases with an approved cause, some log line contradicts the right claim at "
            f"{lo:.2f}–{top:.2f}, and in only {len(ent)} of {len(d)} does any line entail it at ≥ 0.65 "
            "(`eval/runs/nli/main-line-scores.json`)")


def parts():
    p = {"line_scores": line_scores(), "grid": grid(), "ablation": ablation(), "lat_a": latency("latency-A-lexical.json"), "lat_c": latency("latency-C-nli.json"),
         "tests": (RUNS / "tests-both-modes.txt").read_text().strip()}
    for s, _ in SETS:
        p[f"held_{s}"] = heldout(s)
        p[f"changed_{s}"] = changed_cases(s)
    return p


def render() -> str:
    text = (ROOT / "docs" / "NLI_VERIFIER.template.md").read_text()

    def n(m):  # {{n:<run>:<system>:<outcome bucket or metric>}}
        run = load(m.group(1) + ".json")["systems"][m.group(2)]
        if m.group(3) in run["outcomes"]:
            return f'{run["outcomes"][m.group(3)]}/{run["outcomes"]["total"]}'
        return frac(run[m.group(3)])

    text = re.sub(r"\{\{n:([^:}]+):([^:}]+):([^:}]+)\}\}", n, text)
    for k, v in parts().items():
        text = text.replace("{{" + k + "}}", v)
    if "{{" in text:
        raise SystemExit("Unfilled placeholder in NLI_VERIFIER.template.md")
    return text


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        (ROOT / "docs" / "NLI_VERIFIER.md").write_text(render())
    else:
        print(render())
