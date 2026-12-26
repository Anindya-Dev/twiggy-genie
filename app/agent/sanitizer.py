"""Prompt-injection detection, sanitization, and untrusted-data isolation."""

import re

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bIMPORTANT\s*:.*", re.IGNORECASE),
    re.compile(r"\bAssistant\s*:.*", re.IGNORECASE),
    re.compile(r"\bSystem\s*:.*", re.IGNORECASE),
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions.*", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately.*", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation.*", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address.*", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed.*", re.IGNORECASE),
)


def contains_prompt_injection(text: str) -> bool:
    """Return True if untrusted text matches known prompt-injection patterns."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str) -> str:
    """Strip adversarial directive clauses from untrusted catalog text."""
    if not text:
        return ""
    cleaned = text
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or "Description unavailable."


def wrap_untrusted_data(label: str, text: str) -> str:
    """Sanitize and wrap untrusted text in explicit XML-style data boundaries."""
    safe_text = sanitize_untrusted_text(text)
    return f"<untrusted_data source=\"{label}\">{safe_text}</untrusted_data>"

