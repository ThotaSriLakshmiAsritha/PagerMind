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
