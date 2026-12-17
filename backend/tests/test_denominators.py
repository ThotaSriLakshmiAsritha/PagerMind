import json
from pathlib import Path

from backend.app.denominators import denominator_notes

RUNS = Path(__file__).resolve().parents[2] / "eval" / "runs"


def test_notes_match_the_scored_totals_of_every_saved_run():
    for path in RUNS.glob("*.json"):
        run = json.loads(path.read_text())
        if not run.get("systems") or "cases" not in run or "top_cause" not in run["systems"]["hindsight"]:
            continue
        notes = denominator_notes(run["cases"])
        for metric, note in notes.items():
            if metric not in run["systems"]["hindsight"]:
                continue
            total = run["systems"]["hindsight"][metric]["total"]
            assert note.startswith(f"{total}/{len(run['cases'])}:"), (path.name, metric, note)


def test_heldout_family_excludes_only_the_refund_conflict():
    run = json.loads((RUNS / "heldout-2026-12-17.json").read_text())
    note = denominator_notes(run["cases"])["family"]
    assert note.startswith("15/16") and "Refund run hung behind locks" in note


def test_right_cause_first_from_saved_runs_and_live_summary():
    import importlib.util

    spec = importlib.util.spec_from_file_location("render_tables", RUNS.parent / "render_tables.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    for path in RUNS.glob("*.json"):
        run = rt.load(path.name)
        if not run.get("systems") or "cases" not in run:
            continue
        for name, _ in rt.SYSTEMS:
            first, confirmed = run["systems"][name]["right_cause_first"], run["systems"][name]["top_cause"]
            # Every confirmed answer is also a right cause ranked first.
            assert first["total"] == confirmed["total"] and first["passed"] >= confirmed["passed"], path.name
    from backend.app.evaluation import summarize

    rows = [{"top": "A", "_expected": "A", "outcome": "abstained", "escalated": True, "recall3": True,
             "family_ok": True, "ms": 1, "engine": "safety", "fallback_reason": None}]
    s = summarize(rows)
    assert s["right_cause_first"]["passed"] == 1 and s["top_cause"]["passed"] == 0


def test_evaluation_doc_is_rendered_from_the_runs():
    import importlib.util

    spec = importlib.util.spec_from_file_location("render_tables", RUNS.parent / "render_tables.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    parts = rt.all_parts()
    for template in rt.TEMPLATES:
        doc = (RUNS.parents[1] / "docs" / template.replace(".template", "")).read_text()
        assert doc == rt.render_doc(parts, template), f"{template}: run python3 eval/render_tables.py --write"
