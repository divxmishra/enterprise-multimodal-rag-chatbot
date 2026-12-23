"""Detects (and masks) sensitive information with conservative regular expressions.

Used to flag documents at ingestion, and to mask high-risk values (financial and government ids,
secrets) before text is sent to Gemini or shown in an answer. Detection is heuristic, not a
guarantee.
"""
import re

_PATTERNS: dict[str, re.Pattern] = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"(?<![\w+])(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)|\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"),
    "credit_card": re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
    "aadhaar": re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)"),
    "pan": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "us_ssn": re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"),
    "iban": re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}\b"),
    "api_key": re.compile(
        r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b"
        r"|\bAKIA[0-9A-Z]{16}\b"
        r"|\bAIza[0-9A-Za-z_\-]{35}\b"
        r"|\bgh[pousr]_[A-Za-z0-9]{36,}\b"
        r"|\bxox[abpr]-[A-Za-z0-9-]{10,}\b"
    ),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "password": re.compile(r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*\S{4,}"),
}

# Categories masked before text leaves the system (Gemini) or appears in answers.
HIGH_RISK = ("credit_card", "aadhaar", "pan", "us_ssn", "iban", "api_key", "private_key", "password")


def _luhn_ok(number: str) -> bool:
    digits = [int(d) for d in number if d.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _matches(category: str, text: str) -> list[re.Match]:
    found = list(_PATTERNS[category].finditer(text))
    if category == "credit_card":
        found = [m for m in found if _luhn_ok(m.group())]
    return found


def detect(text: str) -> dict[str, int]:
    """Return {category: count} for every category found."""
    result = {}
    for category in _PATTERNS:
        n = len(_matches(category, text))
        if n:
            result[category] = n
    return result


def mask(text: str, categories: tuple[str, ...] = HIGH_RISK) -> str:
    for category in categories:
        for m in sorted(_matches(category, text), key=lambda m: m.start(), reverse=True):
            text = text[: m.start()] + f"[REDACTED {category.upper()}]" + text[m.end():]
    return text
