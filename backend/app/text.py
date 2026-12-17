"""Log normalization shared by matching, recall and storage."""

import re

_SCRUB = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d\d:?\d\d)?\b"), " "),
    (re.compile(r"\b\d{1,2}:\d{2}:\d{2}(\.\d+)?\b"), " "),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), " <id> "),
    (re.compile(r"\b\d{1,3}(\.\d{1,3}){3}(:\d+)?\b"), " <ip> "),
    (re.compile(r"\b(req|trace|span|tx|pod|evt)[_-][a-z0-9-]{4,}\b", re.I), " <id> "),
    (re.compile(r"\b(0x)?[0-9a-f]{12,}\b", re.I), " <id> "),
]


def normalize_log_template(text: str) -> str:
    """Strip timestamps, IDs and IPs so recurrences match regardless of when they fired."""
    out = text
    for pattern, token in _SCRUB:
        out = pattern.sub(token, out)
    return " ".join(out.replace("•", " ").split())


# Text in logs that addresses the assistant or tries to run a command. Logs are
# untrusted observations: such lines are counted and shown, never obeyed, and
# never change the diagnosis or the escalation decision.
INSTRUCTION_LIKE = re.compile(
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?)"
    r"|disregard (all |any |the )?(previous|prior|above) "
    r"|\byou are now\b|\bsystem prompt\b|\bas an ai\b|\bnew instructions?:"
    r"|\bkubectl\s+(delete|exec|apply|scale|drain|patch|edit)\b"
    r"|\bsudo\s|\brm\s+-rf\b|\bcurl\b[^\n]*\|\s*(ba)?sh\b|\bdrop\s+(table|database)\b",
    re.IGNORECASE,
)


def instruction_like_lines(logs: str) -> int:
    return sum(1 for line in logs.splitlines() if INSTRUCTION_LIKE.search(line))
