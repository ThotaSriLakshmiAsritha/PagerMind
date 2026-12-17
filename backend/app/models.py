from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=140)
]
CauseKey = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9_]{3,60}$")
]
# A log pattern that confirmed the root cause: words that must all appear in
# one normalized log line (case-insensitive, substrings, any order).
Signature = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)
]
Claim = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200)
]
Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=4, max_length=500)
]


class Alert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert: Title
    logs: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=4, max_length=1500)
    ]


class Analysis(Alert):
    mode: Literal["both", "baseline"] = "both"


class Resolution(Alert):
    root_cause: Title
    resolution: Note
    failed_fix: Note | None = None
    approved: StrictBool
    outcome: Literal["resolved"] = "resolved"
    cause_key: CauseKey | None = None
    supersedes: str | None = Field(default=None, pattern=r"^INC-[A-Z0-9]{3,12}$")
    # None: use the suggested signature. []: no signature (memory can never confirm).
    cause_signature: list[Signature] | None = Field(default=None, max_length=5)
    # NLI verifier mode only. None: use the suggested claim. "": no claim (never confirms).
    confirming_claim: Claim | None = None
    disconfirming_claim: Claim = ""


class Incident(Alert):
    incident_id: str = Field(pattern=r"^INC-[A-Z0-9]{3,12}$")
    root_cause: Title
    resolution: Note
    failed_fix: Note | None = None
    outcome: Literal["resolved"] = "resolved"
    source: Literal["seed", "review"]
    date: str
    service: Literal["payment-service"] = "payment-service"
    cause_key: str | None = None
    supersedes: str | None = None
    cause_signature: list[str] = []
    # NLI verifier mode only: a declarative sentence today's logs must entail
    # (premise = one log line), and optionally one that would rule the cause out.
    confirming_claim: str = ""
    disconfirming_claim: str = ""
    # Set from Hindsight recall scores; never stored.
    similarity: float | None = None


class UnverifiedHypothesis(BaseModel):
    hypothesis: str
    log_line: str
    check: str
    model: str


class Verification(BaseModel):
    """NLI verifier mode only: the decisive line for the top cause."""
    status: Literal["CONFIRMED", "REFUTED", "UNCONFIRMED"]
    incident_id: str
    line: str | None = None
    entailment: float = 0.0
    contradiction: float = 0.0
    neutral: float = 0.0
    reason: str = ""


class Result(BaseModel):
    mode: Literal["baseline", "hindsight"]
    engine: Literal["groq", "fallback", "safety"] = "safety"
    model: str | None = None
    fallback_reason: str | None = None
    log_signal: str | None = None
    reflect_summary: str | None = None
    hypotheses: list[str]
    next_steps: list[str]
    uncertainty: str
    escalation: bool
    approval_required: Literal[True] = True
    evidence_tier: Literal[
        "generic", "verified_repeat", "similar_precedent", "unconfirmed", "novel", "conflict"
    ] = "generic"
    # The cause_signature pattern found in the current logs, if any.
    confirmed_by: str | None = None
    # NLI verifier mode only (PAGERMIND_VERIFIER_MODE=nli); None in lexical mode.
    verification: Verification | None = None
    # Instruction-like log lines. Shown as a badge, ignored, never change the decision.
    instruction_lines: int = 0
    families: list[str] = []
    failed_fix_warnings: list[str] = []
    warnings: list[str] = []
    # Groq guesses for alerts with no memory evidence. Never change escalation.
    unverified_hypotheses: list[UnverifiedHypothesis] = []
    evidence: list[Incident]


class ResolveIncidentRequest(Alert):
    root_cause: Title | None = None
    resolution: Note | None = None
    failed_fix: Note | None = None
    detection_gap_minutes: float = Field(default=12.0, ge=0.0, le=1440.0)


class PostMortemDraft(Alert):
    draft_id: str
    service: Literal["payment-service"] = "payment-service"
    summary: str
    root_cause: Title
    contributing_factors: list[str]
    what_worked: list[str]
    failed_fix: Note | None = None
    resolution: Note
    detection_gap_minutes: float
    prevention_actions: list[str]
    generated_by: Literal["groq", "rules"]
    # Suggested log pattern that confirms the cause; the reviewer can edit it.
    cause_signature: list[str] = []
    confirming_claim: str = ""
    disconfirming_claim: str = ""
    status: Literal["pending", "approved", "edited", "rejected"] = "pending"
    retained_incident_id: str | None = None
    created_at: str


class CurateDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root_cause: Title | None = None
    resolution: Note | None = None
    failed_fix: Note | None = None
    cause_key: CauseKey | None = None
    supersedes: str | None = Field(default=None, pattern=r"^INC-[A-Z0-9]{3,12}$")
    # None: use the suggested signature. []: no signature (memory can never confirm).
    cause_signature: list[Signature] | None = Field(default=None, max_length=5)
    confirming_claim: Claim | None = None
    disconfirming_claim: Claim | None = None


class MentalModelPattern(BaseModel):
    pattern: str
    frequency: int
    proven_fixes: list[str]
    failed_fixes: list[str]
    incident_ids: list[str]


class MentalModelSummary(BaseModel):
    model_id: str
    name: str
    scope: str
    source: Literal["hindsight_reflect", "groq_synthesis", "rules_consolidation"]
    version: int
    summary: str
    fragile_components: list[str]
    patterns: list[MentalModelPattern]
    avoid_actions: list[str]
    evidence_ids: list[str]
    updated_at: str


class StreamAlert(Alert):
    stream_id: str
    severity: Literal["SEV-1", "SEV-2", "SEV-3"]
    novel: bool
    timestamp: str
    service: Literal["payment-service"] = "payment-service"


class LearningCurveStep(BaseModel):
    step: int
    alert: str
    family: str
    recalled_count: int
    baseline_correct: bool
    memory_correct: bool
    baseline_mttr: float
    memory_mttr: float
    avoided_failed_fix: bool
    baseline_accuracy: float
    memory_accuracy: float
    mental_model_observations: int


class LearningCurveReport(BaseModel):
    simulated: Literal[True] = True
    total_incidents: int
    baseline_avg_mttr: float
    memory_avg_mttr: float
    mttr_reduction_pct: float
    baseline_final_accuracy: float
    memory_final_accuracy: float
    steps: list[LearningCurveStep]


class DiffRequest(BaseModel):
    before: Result
    after: Result


class DiffIncident(BaseModel):
    incident_id: str
    root_cause: str
    similarity: float | None
    reviewed: bool
    failed_fix: str | None


class MemoryDiff(BaseModel):
    changed: bool
    previous_top: str | None
    new_top: str | None
    previous_escalation: bool
    new_escalation: bool
    previous_tier: str
    new_tier: str
    new_evidence: list[DiffIncident]
    dropped_evidence: list[str]
    explanation: str
