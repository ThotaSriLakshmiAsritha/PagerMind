"""Print the evaluation tables in docs/EVALUATION.md from the committed runs.

    python3 eval/render_tables.py > /tmp/tables.md
Every number in the docs comes from eval/runs/*.json via this script.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.denominators import BUCKETS, denominator_notes, outcome_breakdown  # noqa: E402  dependency-free

RUNS = Path(__file__).parent / "runs"
SYSTEMS = (("no_memory", "No memory"), ("keyword_rag", "Keyword RAG (BM25)"), ("hindsight", "Hindsight"))
METRICS = [
    ("right_cause_first", "Right cause ranked #1 (confirmed or not)"),
    ("top_cause", "Confirmed exact cause (answered, not escalated)"),
    ("recall_at_3", "Right past incident in top 3"),
    ("family", "Right failure family"),
    ("confident_wrong", "Confidently wrong (lower is better)"),
]
OUTCOMES_NOTE = ("Outcome breakdown: each case is in exactly one bucket. \"Surfaced\" means the right cause is among the "
                 "top 3 hypotheses; runs saved before candidates were recorded only have the #1 hypothesis, so for them "
                 "it means ranked #1.")


def with_derived(run):
    """Add metrics introduced after a run was saved, computed from its own rows."""
    for name, _ in SYSTEMS:
        summary = run["systems"][name]
        summary["outcomes"] = outcome_breakdown(run["cases"], name)  # always recomputed from the rows
        if "right_cause_first" not in summary:
            rows = [c for c in run["cases"] if c["expected"] is not None]
            passed = sum(1 for c in rows if c[name]["top"] == c["expected"])
            summary["right_cause_first"] = {"passed": passed, "total": len(rows), "ci95": wilson(passed, len(rows))}
    return run


def wilson(passed, total):
    if not total:
        return None
    z, p = 1.96, passed / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [round(max(0, centre - half) * 100), round(min(1, centre + half) * 100)]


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
    out += outcome_rows([(run, s) for s, _ in SYSTEMS])
    out.append("| Latency p50 / p95 | " + " | ".join(
        f'{run["systems"][s]["latency_ms"]["p50"]} / {run["systems"][s]["latency_ms"]["p95"]} ms' for s, _ in SYSTEMS) + " |")
    out.append("")
    out.append("Denominators:")
    notes = denominator_notes(run["cases"])
    for key, label in METRICS:
        if key in run["systems"]["hindsight"]:
            out.append(f"- {label}: {notes[key]}")
    out.append(f"- {OUTCOMES_NOTE} {notes['outcomes']}")
    return "\n".join(out)


def outcome_rows(cols):
    """cols: (run, system) per column. One row per bucket, then the check that they sum to the set size."""
    out = []
    for key, label in BUCKETS:
        out.append(f"| Outcome: {label} | " + " | ".join(
            f'{r["systems"][s]["outcomes"][key]}/{r["systems"][s]["outcomes"]["total"]}' for r, s in cols) + " |")
    return out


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
    out += outcome_rows([(r, s) for s, _, r in cols])

    def engines(r, s):
        e = r["systems"][s].get("engines")
        if e is None:  # runs from before engine counts were recorded: count the rows
            e = {k: sum(1 for c in r["cases"] if c[s]["engine"] == k) for k in ("groq", "fallback", "safety")}
        return f'{e["groq"]} / {e["fallback"]} / {e["safety"]}'

    out.append("| Answers from groq / fallback / safety | " + " | ".join(engines(r, s) for s, _, r in cols) + " |")
    return "\n".join(out)


def before_after(before, after, metrics):
    """Hindsight-style compact table: each system, before -> after."""
    out = ["| Metric | " + " | ".join(l for _, l in SYSTEMS) + " |", "|---|---:|---:|---:|"]
    for key, label in metrics:
        cells = []
        for s, _ in SYSTEMS:
            b, a = before["systems"][s][key], after["systems"][s][key]
            if isinstance(b, dict):
                b, a = f'{b["passed"]}/{b["total"]}', f'{a["passed"]}/{a["total"]}'
            else:
                b, a = f'{b}/{before["systems"][s]["total"]}', f'{a}/{after["systems"][s]["total"]}'
            cells.append(f"{b} → {a}")
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    if all("outcomes" in r["systems"]["hindsight"] for r in (before, after)):
        for key, label in BUCKETS:
            out.append(f"| Outcome: {label} | " + " | ".join(
                f'{before["systems"][s]["outcomes"][key]} → {after["systems"][s]["outcomes"][key]}' for s, _ in SYSTEMS) + " |")
    return "\n".join(out)


def labelled_columns(runs):
    """runs: (label, run) pairs of the same set, shown as separate columns per system. Never merged."""
    cols = [(s, l, lab, r) for s, l in SYSTEMS for lab, r in runs]
    out = ["| Metric | " + " | ".join(f"{l}, {lab}" for _, l, lab, _ in cols) + " |", "|---|" + "---:|" * len(cols)]
    for key, label in METRICS:
        if any(key not in r["systems"]["hindsight"] for _, r in runs):
            continue
        out.append(f"| {label} | " + " | ".join(
            f'{r["systems"][s][key]["passed"]}/{r["systems"][s][key]["total"]}' for s, _, _, r in cols) + " |")
    out += outcome_rows([(r, s) for s, _, _, r in cols])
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
    run = json.loads((RUNS / name).read_text())
    return with_derived(run) if run.get("systems") and "cases" in run else run


V3_LABEL = "Freshest test set: written before the last round of changes, never tuned on"
V3_NOTE = ("The intervals are wide: only 8 of the 15 cases are reworded repeats with a right cause to find. "
           "The one Hindsight confidently-wrong case is a known limitation: on the look-alike \"Checkout 503s, DB pool full\" "
           "the line \"settlement-worker idle, 0 connections held\" matched the cause signature \"settlement connection\" "
           "by word overlap; the matcher does not read the \"0\".")


def _parts():
    main, held, curve = load("main-2026-12-17.json"), load("heldout-2026-12-17.json"), load("curve-2026-12-17.json")
    v3 = load("heldout_v3-2026-12-17.json")
    parts = {"v3_label": V3_LABEL, "v3": set_table(v3), "v3_note": V3_NOTE, "v3_cases": case_table(v3),
             "main": set_table(main), "heldout": set_table(held), "heldout_cases": case_table(held), "curve": curve_table(curve)}
    if (RUNS / "heldout-after-fix-2026-12-17.json").exists():
        after = load("heldout-after-fix-2026-12-17.json")
        parts["heldout_after_fix"] = labelled_columns([("original run, before fix (blind)", held), (after["label"], after)])
        parts["heldout_after_fix_cases"] = case_table(after)
    if (RUNS / "heldout-groq-2026-12-17.json").exists():
        held_groq = load("heldout-groq-2026-12-17.json")
        parts["heldout_groq"] = set_table(held_groq)
        parts["heldout_paired"] = paired_table(held, held_groq)
        parts["heldout_groq_cases"] = case_table(held_groq)
    if (RUNS / "main-after-fix-2026-12-17.json").exists():
        parts["main_after_fix"] = set_table(load("main-after-fix-2026-12-17.json"))
        parts["curve_after_fix"] = curve_table(load("curve-after-fix-2026-12-17.json"))
    if (RUNS / "main-sigmatch-2026-12-17.json").exists():
        mf, ms = load("main-after-fix-2026-12-17.json"), load("main-sigmatch-2026-12-17.json")
        cf, cs = load("curve-after-fix-2026-12-17.json"), load("curve-sigmatch-2026-12-17.json")
        parts["main_sigmatch_ba"] = before_after(mf, ms, METRICS)
        parts["curve_sigmatch_ba"] = before_after(cf, cs, [("right", "Right (correct + right escalations)"), ("correct", "Correct"),
                                                          ("abstained", "Missed"), ("confident_wrong", "Confidently wrong")])
    if (RUNS / "main-groq-2026-12-17.json").exists() and (RUNS / "main-groq-2026-12-17.json").stat().st_size:
        parts["main_paired"] = paired_table(main, load("main-groq-2026-12-17.json"))
    if (RUNS / "lookalikes_v2-2026-12-17.json").exists():
        v2, v2_groq = load("lookalikes_v2-2026-12-17.json"), load("lookalikes_v2-groq-2026-12-17.json")
        parts["v2"] = set_table(v2)
        parts["v2_paired"] = paired_table(v2, v2_groq)
        parts["v2_cases"] = case_table(v2)
    return parts


TEMPLATES = ("EVALUATION.template.md", "DEMO_SCRIPT.template.md")
DOCS = Path(__file__).resolve().parents[1] / "docs"


def _number(match) -> str:
    """{{n:<run file stem>:<system>:<metric>}} -> "passed/total" from that run."""
    run = load(match.group(1) + ".json")
    system = run["systems"][match.group(2)]
    if match.group(3).startswith("outcomes."):
        return f'{system["outcomes"][match.group(3).split(".", 1)[1]]}/{system["outcomes"]["total"]}'
    value = system[match.group(3)]
    if isinstance(value, dict):
        return f'{value["passed"]}/{value["total"]}'
    return f'{value}/{run["systems"][match.group(2)]["total"]}'


def render_doc(parts, template: str = "EVALUATION.template.md") -> str:
    """A docs template with every {{part}} and {{n:run:system:metric}} filled from the run files."""
    import re

    text = (DOCS / template).read_text()
    text = re.sub(r"\{\{n:([^:}]+):([^:}]+):([^:}]+)\}\}", _number, text)
    for key, value in parts.items():
        text = text.replace("{{" + key + "}}", value.replace("Denominators:", "**Why the denominators differ** (generated from the run file):"))
    if "{{" in text:
        raise SystemExit(f"Unfilled placeholder in {template}")
    return text


def all_parts():
    return _parts()


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which == "--write":
        parts = _parts()
        for name in TEMPLATES:
            (DOCS / name.replace(".template", "")).write_text(render_doc(parts, name))
        sys.exit(0)
    parts = _parts()
    print(parts[which] if which in parts else "\n\n".join(parts.values()))
