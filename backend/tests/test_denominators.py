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
