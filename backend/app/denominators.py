"""Why each metric has the denominator it has. Dependency-free so that
eval/render_tables.py can use it on saved runs without the app's packages."""


def denominator_notes(cases: list[dict]) -> dict[str, str]:
    """cases: evaluation rows with "alert", "kind", "expected" and a per-system
    row carrying "family_ok" (None when the case has no single family)."""
    total = len(cases)
    no_answer = [c for c in cases if c.get("expected") is None]
    any_system = next((k for k in ("hindsight", "keyword_rag", "no_memory") if cases and k in cases[0]), None)
    no_family = [c for c in cases if any_system and c[any_system].get("family_ok") is None]
    no_ids = [c for c in cases if any_system and c[any_system].get("recall3") is None]

    def names(rows):
        return "; ".join(f'"{c["alert"]}" ({c["kind"]})' for c in rows)

    answer = (
        f"{total - len(no_answer)}/{total}: counted only on cases with one approved cause. "
        + (f"Excluded {len(no_answer)} whose right answer is to escalate: {names(no_answer)}." if no_answer else "")
    )
    family = (
        f"{total - len(no_family)}/{total}: counted only on cases that belong to one of the four failure families. "
        + (f"Excluded {len(no_family)} with no single family (cascades span two; novel alerts and ledger-lock conflicts are in none): {names(no_family)}."
           if no_family else "")
    )
    recall = (
        f"{total - len(no_ids)}/{total}: counted only on cases with a known past incident to find. "
        + (f"Excluded {len(no_ids)}: {names(no_ids)}." if no_ids else "")
    )
    every = f"{total}/{total}: every case counts."
    return {
        "top_cause": answer.strip(),
        "right_cause_first": answer.strip(),
        "recall_at_3": recall.strip(),
        "family": family.strip(),
        "outcomes": every,
        "confident_wrong": every,
    }


# Each case lands in exactly one bucket, so the counts always sum to the set size.
BUCKETS = (
    ("confirmed_correct", "Confirmed correct"),
    ("escalated_right_surfaced", "Escalated, right cause surfaced in the top candidates"),
    ("correctly_escalated", "Correctly escalated (case expects escalation: novel, conflict, look-alike)"),
    ("escalated_not_surfaced", "Escalated without the right cause surfaced"),
    ("confident_wrong", "Confidently wrong"),
)


def bucket(row: dict, expected: str | None) -> str:
    """row: one system's measurement. "candidates" (top 3 hypotheses) is recorded
    by runs saved from 2026-12-17 on; older rows only have "top", the #1 cause."""
    if not row["escalated"]:
        return "confirmed_correct" if expected is not None and row["top"] == expected else "confident_wrong"
    if expected is None:
        return "correctly_escalated"
    surfaced = row.get("candidates") or ([row["top"]] if row.get("top") else [])
    return "escalated_right_surfaced" if expected in surfaced else "escalated_not_surfaced"


def outcome_breakdown(cases: list[dict], system: str) -> dict:
    counts = {key: 0 for key, _ in BUCKETS}
    for c in cases:
        counts[bucket(c[system], c["expected"])] += 1
    return {**counts, "total": len(cases)}
