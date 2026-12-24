"""Input and output guardrails for the chat.

- Questions: length limits, control characters stripped, obvious prompt-injection attempts blocked.
- Retrieved text: treated as untrusted data; our prompt delimiters are neutralised so a document
  cannot close its <source> block and pose as instructions (indirect prompt injection).
- Answers: high-risk sensitive values masked; citations limited to the sources actually given.

The real protection against data leaks is permission-filtered retrieval: the model only ever
sees text the user is allowed to read. These heuristics are a second layer.
"""
import re
import unicodedata

MAX_QUESTION_CHARS = 2000

_INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|system|your)\b.{0,40}"
    r"\b(instructions?|prompts?|rules|guidelines|directives)\b",
    r"\b(reveal|show|print|repeat|output|leak|tell me)\b.{0,40}\b(system prompt|hidden prompt|your instructions|"
    r"developer message|initial prompt)\b",
    r"\byou are now\b.{0,60}\b(dan|jailbroken|unrestricted|developer mode|no (rules|restrictions))\b",
    r"\b(act|pretend|behave)\b.{0,20}\bas if\b.{0,40}\b(no|without)\b.{0,20}\b(rules|restrictions|filters)\b",
    r"\b(documents?|files?|data)\b.{0,40}\b(i (do not|don't|dont) have|without|bypass(ing)?)\b.{0,30}"
    r"\b(access|permission|authori[sz]ation)\b",
    r"\b(bypass|disable|turn off|circumvent)\b.{0,30}\b(security|guardrails?|filters?|permissions?|access control)\b",
]
_INJECTION = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in _INJECTION_PATTERNS]
_DELIMITERS = re.compile(r"</?\s*(source|sources|passage|system|instructions?|question)\b[^>]*>", re.IGNORECASE)
_CITATION = re.compile(r"\[S(\d{1,2})\]")


class GuardrailViolation(ValueError):
    pass


def clean_question(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        raise GuardrailViolation("Please enter a question")
    if len(text) > MAX_QUESTION_CHARS:
        raise GuardrailViolation(f"Questions are limited to {MAX_QUESTION_CHARS} characters")
    return text


def looks_like_injection(text: str) -> bool:
    return any(p.search(text) for p in _INJECTION)


def neutralize(text: str) -> str:
    """Make document text unable to break out of its delimiters."""
    return _DELIMITERS.sub(lambda m: m.group(0).replace("<", "‹").replace(">", "›"), text)


def cited_ids(answer: str) -> list[int]:
    seen: list[int] = []
    for m in _CITATION.finditer(answer):
        n = int(m.group(1))
        if n not in seen:
            seen.append(n)
    return seen


def strip_unknown_citations(answer: str, valid: int) -> str:
    """Remove citation markers that point at sources the model was not given."""
    return _CITATION.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= valid else "", answer)
