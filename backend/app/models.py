from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=140)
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


class Incident(Alert):
    incident_id: str = Field(pattern=r"^INC-[A-Z0-9]{3,12}$")
    root_cause: Title
    resolution: Note
    failed_fix: Note | None = None
    outcome: Literal["resolved"] = "resolved"
    source: Literal["seed", "review"]
    date: str
    service: Literal["payment-service"] = "payment-service"


class Result(BaseModel):
    mode: Literal["baseline", "hindsight"]
    engine: Literal["groq", "fallback", "safety"] = "safety"
    model: str | None = None
    fallback_reason: str | None = None
    log_signal: str | None = None
    hypotheses: list[str]
    next_steps: list[str]
    uncertainty: str
    escalation: bool
    approval_required: Literal[True] = True
    evidence: list[Incident]
