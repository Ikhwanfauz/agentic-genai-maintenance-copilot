import re
from typing import Any

_PRIVATE_TEXT = re.compile(
    r"(?i)\b(?:[a-z][a-z0-9+.-]*://[^\s@]+@[^\s]+"
    r"|bearer\s+[a-z0-9._~+/=-]+"
    r"|[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}"
    r"|(?:api[_ -]?key|password|token|secret)\s*[:=]\s*[^\s,;]+"
    r"|(?:sk-(?:proj-)?|github_pat_|gh[pousr]_|hf_)[a-z0-9_-]{16,})"
)
_PRIVATE_FIELDS = {"technician", "email", "password", "token", "authorization", "api_key"}
WORKFLOW_FAILURE = "The agent workflow could not be completed."
INTERRUPTED_START = "The investigation was interrupted and was not retried."
INTERRUPTED_BEFORE_CHECKPOINT = (
    "The investigation was interrupted before it started. You can try again."
)
REFUNDED_START = "interrupted_before_checkpoint"
TOOL_FAILURE = "The investigation tool failed."


def redact_text(value: str) -> str:
    return _PRIVATE_TEXT.sub("[redacted]", value)


def minimize_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[redacted]" if key.lower() in _PRIVATE_FIELDS else minimize_payload(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [minimize_payload(item) for item in value]
    return redact_text(value) if isinstance(value, str) else value
