"""Line-level NLI verification of a past incident's cause against today's logs.

Optional mode (PAGERMIND_VERIFIER_MODE=nli). The default mode, lexical, never
imports this module's model and keeps the cause-signature matcher.

Each log line (cleaned of timestamp/level prefixes) is the premise; the
incident's confirming_claim (and, if any, disconfirming_claim) is the hypothesis.
All pairs of one request go to the model in one batched call.
"""

import logging
import re
from dataclasses import dataclass
from typing import Callable, Literal

log = logging.getLogger("pagermind.verifier")

Scores = dict[str, float]  # entailment / contradiction / neutral
Predict = Callable[[list[tuple[str, str]]], list[Scores]]
Status = Literal["CONFIRMED", "REFUTED", "UNCONFIRMED"]

ENTAIL_THRESHOLD = 0.65
CONTRA_THRESHOLD = 0.5

_PREFIX = re.compile(
    r"^\s*(?:\[?\d{4}-\d{2}-\d{2}[T ][\d:.,]+Z?\]?|\[?\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?\]?)?\s*"
    r"(?:\[?(?:level=)?(?:TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ERR|FATAL|CRIT|CRITICAL)\]?:?)?\s*",
    re.I,
)


def clean_line(line: str) -> str:
    """Strip a leading timestamp and level; keep the rest verbatim."""
    return _PREFIX.sub("", line, count=1).strip(" •-\t")


# Zero-count guard: only explicit zero counts of the resource and "idle" next to
# the claim's subject. Deliberately NOT: ok, normal, healthy, "no X", "not X".
_ZERO = re.compile(
    r"(?<![\d.])0\s+(?:connections?|leases?|workers?|messages?|in[- ]flight)\b"
    r"|\b(?:connections?|leases?|lag|in[_ -]?flight)\s*[=:]\s*0(?![\d.])"
    r"|\bheld\s*:\s*0(?![\d.])",
    re.I,
)


def _subject(claim: str) -> str | None:
    """The claim's subject: the first content word ("The settlement worker ..." -> "settlement")."""
    for w in re.findall(r"[a-z][a-z_-]+", claim.lower()):
        if w not in {"the", "a", "an", "logs", "log", "show", "shows", "our", "one", "some"}:
            return w
    return None


def zero_count_guard(line: str, claim: str) -> bool:
    if _ZERO.search(line):
        return True
    subj = _subject(claim)
    if not subj:
        return False
    # "idle" directly next to the claim's subject.
    # The subject may carry one head word ("settlement worker", "settlement-worker").
    pat = (rf"\b{re.escape(subj)}(?:[\s_-]\w+)?\s*[,:=]?\s*(?:status\s*[=:]\s*)?idle\b"
           rf"|\bidle\s+{re.escape(subj)}\b")
    return re.search(pat, line, re.I) is not None


@dataclass
class Verdict:
    status: Status
    line: str | None = None
    entailment: float = 0.0
    contradiction: float = 0.0
    neutral: float = 0.0
    reason: str = ""


@dataclass
class Claim:
    confirming: str
    disconfirming: str = ""


class NeuroSymbolicVerifier:
    def __init__(self, predict: Predict | None, entail: float = ENTAIL_THRESHOLD, contra: float = CONTRA_THRESHOLD):
        self.predict = predict
        self.entail = entail
        self.contra = contra

    def verify(self, logs: str, claim: Claim) -> Verdict:
        return self.verify_many(logs, [claim])[0]

    def verify_many(self, logs: str, claims: list[Claim]) -> list[Verdict]:
        """One batched model call for every (line, claim) pair of every candidate."""
        try:
            originals = [l for l in logs.splitlines() if l.strip()]
            cleaned = [clean_line(l) or l.strip() for l in originals]
            jobs: list[tuple[int, str, int]] = []  # (claim idx, kind, line idx)
            pairs: list[tuple[str, str]] = []
            for ci, c in enumerate(claims):
                if not c.confirming.strip():
                    continue
                for kind, text in (("confirm", c.confirming), ("refute", c.disconfirming)):
                    if text.strip():
                        for li, line in enumerate(cleaned):
                            jobs.append((ci, kind, li))
                            pairs.append((line, text))
            if pairs and self.predict is None:
                raise RuntimeError("NLI model not loaded")
            scores = self.predict(pairs) if pairs else []
            if len(scores) != len(pairs):
                raise RuntimeError(f"predict returned {len(scores)} scores for {len(pairs)} pairs")
            per: dict[int, dict[str, list[tuple[int, Scores]]]] = {}
            for (ci, kind, li), s in zip(jobs, scores):
                per.setdefault(ci, {"confirm": [], "refute": []})[kind].append((li, s))
            return [self._decide(claims[ci], per.get(ci), originals) for ci in range(len(claims))]
        except Exception as exc:
            log.warning("verifier error, failing closed: %s", exc)
            return [Verdict("UNCONFIRMED", reason="verifier_error_fail_closed") for _ in claims]

    def _decide(self, claim: Claim, rows, originals: list[str]) -> Verdict:
        if not claim.confirming.strip():
            return Verdict("UNCONFIRMED", reason="no_confirming_claim")
        if not rows or not rows["confirm"]:
            return Verdict("UNCONFIRMED", reason="no_log_lines")

        def v(status, li, s, reason):
            return Verdict(status, originals[li], s["entailment"], s["contradiction"], s["neutral"], reason)

        # 1. A line entails the disconfirming claim.
        if rows["refute"]:
            li, s = max(rows["refute"], key=lambda r: r[1]["entailment"])
            if s["entailment"] >= self.entail:
                return v("REFUTED", li, s, "entails_disconfirming_claim")
        # 2. A line contradicts the confirming claim.
        li, s = max(rows["confirm"], key=lambda r: r[1]["contradiction"])
        if s["contradiction"] >= self.contra:
            return v("REFUTED", li, s, "contradicts_confirming_claim")
        # 3. A line entails the confirming claim, unless the zero-count guard fires on it.
        li, s = max(rows["confirm"], key=lambda r: r[1]["entailment"])
        if s["entailment"] >= self.entail:
            if zero_count_guard(originals[li], claim.confirming):
                return v("UNCONFIRMED", li, s, "zero_count_guard")
            return v("CONFIRMED", li, s, "entails_confirming_claim")
        # 4. Nothing decisive.
        return v("UNCONFIRMED", li, s, "below_thresholds")
