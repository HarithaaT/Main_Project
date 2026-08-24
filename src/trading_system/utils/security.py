"""Security helpers for safe logging and secret handling."""

from __future__ import annotations

import re
from typing import Any


_SENSITIVE_KEYS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "totp",
    "jwt",
)


def mask_value(value: Any, keep_start: int = 2, keep_end: int = 2) -> str:
    """Return a masked representation that avoids leaking secret contents."""
    text = "" if value is None else str(value)
    if len(text) <= keep_start + keep_end:
        return "*" * max(len(text), 8)
    return f"{text[:keep_start]}{'*' * (len(text) - keep_start - keep_end)}{text[-keep_end:]}"


def redact_text(text: str) -> str:
    """Best-effort redaction for common key=value patterns in log text."""
    redacted = text

    def _replace(match: re.Match[str]) -> str:
        prefix = match.group(1)
        value = match.group(2)
        if value.upper() in {"SET", "MISSING", "TRUE", "FALSE", "NONE"}:
            return f"{prefix}{value}"
        return f"{prefix}{mask_value(value)}"

    for key in _SENSITIVE_KEYS:
        redacted = re.sub(
            rf"(?i)({key}\s*[:=]\s*)([^,\s]+)",
            _replace,
            redacted,
        )
    return redacted
