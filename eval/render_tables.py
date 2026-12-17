"""Print the evaluation tables in docs/EVALUATION.md from the committed runs.

    python3 eval/render_tables.py > /tmp/tables.md
Every number in the docs comes from eval/runs/*.json via this script.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.denominators import denominator_notes  # noqa: E402  dependency-free

RUNS = Path(__file__).parent / "runs"
SYSTEMS = (("no_memory", "No memory"), ("keyword_rag", "Keyword RAG (BM25)"), ("hindsight", "Hindsight"))
METRICS = [
    ("top_cause", "Exact cause (cases with a known answer)"),
    ("recall_at_3", "Right past incident in top 3"),
    ("family", "Right failure family"),
    ("escalation", "Right escalation call"),
    ("confident_wrong", "Confidently wrong (lower is better)"),
    ("escalated_right_candidate", "Escalated, right cause shown as unconfirmed candidate"),
]


def fmt(x):
    if not x["ci95"]:
        return f'{x["passed"]}/{x["total"]}'
    return f'{x["passed"]}/{x["total"]} (95% CI {x["ci95"][0]}–{x["ci95"][1]}%)'


def set_table(run):
    out = ["| Metric | " + " | ".join(l for _, l in SYSTEMS) + " |", "|---|---:|---:|---:|"]
    for key, label in METRICS:
        if key not in run["systems"]["hindsight"]:
            continue  # metric added after this run
        out.append(f"| {label} | " + " | ".join(fmt(run["systems"][s][key]) for s, _ in SYSTEMS) + " |")
    out.append("| Latency p50 / p95 | " + " | ".join(
        f'{run["systems"][s]["latency_ms"]["p50"]} / {run["systems"][s]["latency_ms"]["p95"]} ms' for s, _ in SYSTEMS) + " |")
    out.append("")
    out.append("Denominators:")
    notes = denominator_notes(run["cases"])
    for key, label in METRICS:
        if key in run["systems"]["hindsight"]:
            out.append(f"- {label}: {notes[key]}")
    return "\n".join(out)


def paired_table(rules, groq):
    """Rules-only and Groq runs of the same set, side by side. Never merged."""
    cols = [(s, l, r) for s, l in SYSTEMS for r in (rules, groq)]
    head = " | ".join(f"{l} ({'rules' if r is rules else 'Groq'})" for _, l, r in cols)
    out = [f"| Metric | {head} |", "|---|" + "---:|" * len(cols)]
    for key, label in METRICS:
        if any(key not in r["systems"]["hindsight"] for r in (rules, groq)):
            continue
        out.append(f"| {label} | " + " | ".join(
            f'{r["systems"][s][key]["passed"]}/{r["systems"][s][key]["total"]}' for s, _, r in cols) + " |")

    def engines(r, s):
        e = r["systems"][s].get("engines")
        if e is None:  # runs from before engine counts were recorded: count the rows
            e = {k: sum(1 for c in r["cases"] if c[s]["engine"] == k) for k in ("groq", "fallback", "safety")}
        return f'{e["groq"]} / {e["fallback"]} / {e["safety"]}'

    out.append("| Answers from groq / fallback / safety | " + " | ".join(engines(r, s) for s, _, r in cols) + " |")
    return "\n".join(out)


def case_table(run):
    out = ["| Case | Kind | " + " | ".join(l for _, l in SYSTEMS) + " |", "|---|---|---|---|---|"]
    for c in run["cases"]:
        out.append(f'| {c["alert"]} | {c["kind"]} | ' + " | ".join(c[s]["outcome"].replace("_", " ") for s, _ in SYSTEMS) + " |")
    return "\n".join(out)


def curve_table(run):
    out = ["| System | Right (correct + right escalations) | Correct | Right escalations | Missed | Confidently wrong |",
           "|---|---:|---:|---:|---:|---:|"]
    for s, label in SYSTEMS:
        v = run["systems"][s]
        out.append(f'| {label} | {v["right"]}/{v["total"]} (95% CI {v["ci95"][0]}–{v["ci95"][1]}%) | {v["correct"]} | '
                   f'{v["abstained_correctly"]} | {v["abstained"]} | {v["confident_wrong"]}/{v["total"]} '
                   f'(95% CI {v["confident_wrong_ci95"][0]}–{v["confident_wrong_ci95"][1]}%) |')
    return "\n".join(out)


def load(name):
    return json.loads((RUNS / name).read_text())


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    main, held, curve = load("main-2026-12-17.json"), load("heldout-2026-12-17.json"), load("curve-2026-12-17.json")
    parts = {"main": set_table(main), "heldout": set_table(held), "heldout_cases": case_table(held), "curve": curve_table(curve)}
    if (RUNS / "heldout-groq-2026-12-17.json").exists():
        held_groq = load("heldout-groq-2026-12-17.json")
        parts["heldout_groq"] = set_table(held_groq)
        parts["heldout_paired"] = paired_table(held, held_groq)
        parts["heldout_groq_cases"] = case_table(held_groq)
    if (RUNS / "main-after-fix-2026-12-17.json").exists():
        parts["main_after_fix"] = set_table(load("main-after-fix-2026-12-17.json"))
        parts["curve_after_fix"] = curve_table(load("curve-after-fix-2026-12-17.json"))
    if (RUNS / "main-groq-2026-12-17.json").exists() and (RUNS / "main-groq-2026-12-17.json").stat().st_size:
        parts["main_paired"] = paired_table(main, load("main-groq-2026-12-17.json"))
    if (RUNS / "lookalikes_v2-2026-12-17.json").exists():
        v2, v2_groq = load("lookalikes_v2-2026-12-17.json"), load("lookalikes_v2-groq-2026-12-17.json")
        parts["v2"] = set_table(v2)
        parts["v2_paired"] = paired_table(v2, v2_groq)
        parts["v2_cases"] = case_table(v2)
    print(parts[which] if which in parts else "\n\n".join(parts.values()))
