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


def test_outcome_buckets_sum_to_the_set_size_for_every_saved_run():
    import importlib.util

    from backend.app.denominators import BUCKETS, bucket

    spec = importlib.util.spec_from_file_location("render_tables", RUNS.parent / "render_tables.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    checked = 0
    for path in RUNS.glob("*.json"):
        run = rt.load(path.name)
        if not run.get("systems") or "cases" not in run or not run["cases"] or "top_cause" not in run["systems"]["hindsight"]:
            continue
        for name, _ in rt.SYSTEMS:
            o = run["systems"][name]["outcomes"]
            assert sum(o[k] for k, _ in BUCKETS) == o["total"] == len(run["cases"]), (path.name, name, o)
            # Confidently wrong bucket agrees with the confidently-wrong metric.
            assert o["confident_wrong"] == run["systems"][name]["confident_wrong"]["passed"], (path.name, name)
            # Confirmed correct bucket agrees with the confirmed-exact-cause metric.
            assert o["confirmed_correct"] == run["systems"][name]["top_cause"]["passed"], (path.name, name)
        checked += 1
    assert checked >= 5
    # Each kind of row goes to exactly the bucket it should.
    assert bucket({"escalated": False, "top": "A"}, "A") == "confirmed_correct"
    assert bucket({"escalated": False, "top": "B"}, "A") == "confident_wrong"
    assert bucket({"escalated": False, "top": "B"}, None) == "confident_wrong"
    assert bucket({"escalated": True, "top": "B"}, None) == "correctly_escalated"
    assert bucket({"escalated": True, "top": "B", "candidates": ["B", "A"]}, "A") == "escalated_right_surfaced"
    assert bucket({"escalated": True, "top": "B", "candidates": ["B", "C"]}, "A") == "escalated_not_surfaced"
    assert bucket({"escalated": True, "top": "A"}, "A") == "escalated_right_surfaced"


def test_live_summary_has_outcomes_and_no_escalation_metric():
    from backend.app.evaluation import summarize

    rows = [
        {"top": "A", "candidates": ["A"], "_expected": "A", "outcome": "correct", "escalated": False},
        {"top": "B", "candidates": ["B", "A"], "_expected": "A", "outcome": "abstained", "escalated": True},
        {"top": "B", "candidates": ["B"], "_expected": None, "outcome": "abstained_correctly", "escalated": True},
        {"top": "B", "candidates": ["B"], "_expected": None, "outcome": "confident_wrong", "escalated": False},
    ]
    for r in rows:
        r.update(recall3=None, family_ok=None, ms=1, engine="fallback", fallback_reason=None)
    s = summarize(rows)
    assert "escalation" not in s and "escalated_right_candidate" not in s
    assert s["outcomes"] == {"confirmed_correct": 1, "escalated_right_surfaced": 1, "correctly_escalated": 1,
                             "escalated_not_surfaced": 0, "confident_wrong": 1, "total": 4}


def test_heldout_after_fix_run_label_matches_the_api():
    from backend.app.evaluation import SET_LABELS

    run = json.loads((RUNS / "heldout-after-fix-2026-12-17.json").read_text())
    assert run["label"] == SET_LABELS["heldout"] == run.get("label")
    assert run["groq_key"] is False and run["groq_replies"] == 0
    original = json.loads((RUNS / "heldout-2026-12-17.json").read_text())
    assert "label" not in original


def test_v3_headline_run_and_label():
    from backend.app.eval_dataset import case_set
    from backend.app.evaluation import SET_LABELS

    run = json.loads((RUNS / "heldout_v3-2026-12-17.json").read_text())
    assert len(case_set("heldout_v3")) == len(run["cases"]) == 15
    assert run["groq_key"] is False and run["groq_replies"] == 0
    h, k, n = (run["systems"][s] for s in ("hindsight", "keyword_rag", "no_memory"))
    assert [x["right_cause_first"]["passed"] for x in (h, k, n)] == [7, 4, 0]
    assert [x["confident_wrong"]["passed"] for x in (h, k, n)] == [1, 1, 9]
    assert SET_LABELS["heldout_v3"].startswith("Freshest test set")
