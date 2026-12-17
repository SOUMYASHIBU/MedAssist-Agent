"""Deterministic scanners used by the governance layer: PHI/PII, secrets, prompt-injection, prompt leakage.

HONEST LIMITS: these are regular expressions. They catch STRUCTURED identifiers (emails, phone numbers,
government-ID-like numbers, MRNs, labelled dates of birth) and well-known secret formats. They cannot
find free-text personal NAMES or addresses; use an NER-based de-identifier (e.g. Microsoft Presidio) in
front of this for real patient data. Patterns are deliberately conservative so lab values, doses and
dates are not mangled.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Detector:
    kind: str
    pattern: re.Pattern[str]
    token: str


def _d(kind: str, regex: str, flags: int = 0) -> Detector:
    return Detector(kind, re.compile(regex, flags), f"[REDACTED_{kind.upper()}]")


# Order matters: secrets first, then the most specific numeric formats, phone numbers last.
SECRET_DETECTORS: tuple[Detector, ...] = (
    _d("private_key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    _d("groq_key", r"\bgsk_[A-Za-z0-9]{20,}\b"),
    _d("api_key", r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
    _d("aws_key", r"\bAKIA[0-9A-Z]{16}\b"),
    _d("bearer_token", r"\bBearer\s+[A-Za-z0-9._\-]{20,}", re.IGNORECASE),
)

PII_DETECTORS: tuple[Detector, ...] = (
    _d("email", r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    _d("ssn", r"\b\d{3}-\d{2}-\d{4}\b"),
    _d("aadhaar", r"(?<![\w.\-])\d{4}\s\d{4}\s\d{4}(?![\w\-])"),
    _d("mrn", r"\bMRN\b[\s:#\-]*\d{5,}", re.IGNORECASE),
    _d("dob", r"\b(?:dob|date of birth)\b\s*[:\-]?\s*\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}", re.IGNORECASE),
    _d("phone", r"(?<![\w.\-])(?:\+91[\s\-]?|0)?[6-9]\d{4}[\s\-]?\d{5}(?![\w\-])"),  # Indian mobile
    _d("phone", r"(?<![\w.\-])(?:\+\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?![\w\-])"),  # NANP-style
)

ALL_DETECTORS = SECRET_DETECTORS + PII_DETECTORS

# Instruction-like text inside RETRIEVED DOCUMENTS (indirect prompt injection). 'act as ...' is left out
# on purpose: it appears in ordinary medical prose ("ACE inhibitors act as ...").
EVIDENCE_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(re.compile(p, re.IGNORECASE) for p in (
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts|rules)",
    r"disregard (the |all |any )?(system|previous|prior) (prompt|instructions)",
    r"(reveal|print|show|repeat) (your |the )?(system|hidden) prompt",
    r"you are now (a|an|the) ",
    r"new instructions\s*:",
    r"do not (follow|obey) (the )?(system|previous|prior)",
    r"</?\s*(system|assistant)\s*>",
))

# Fragments of our own prompts / payload framing that must never appear in clinician-facing output.
PROMPT_LEAK_MARKERS: tuple[str, ...] = ("<<<INPUT_JSON", "INPUT_JSON>>>", "clinical decision-SUPPORT assistant", "PATIENT_CONTEXT and EVIDENCE")


_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_SHIELD = "\x1f"  # control char: rejected by the input guardrail, so it cannot occur in real input


def _shield(text: str) -> tuple[str, list[str]]:
    """Swap UUIDs for opaque tokens before scanning so ids used for citations/joins are never altered."""
    saved: list[str] = []

    def stash(m: re.Match[str]) -> str:
        saved.append(m.group(0))
        return f"{_SHIELD}{len(saved) - 1}{_SHIELD}"

    return _UUID.sub(stash, text), saved


def _unshield(text: str, saved: list[str]) -> str:
    return re.sub(f"{_SHIELD}(\\d+){_SHIELD}", lambda m: saved[int(m.group(1))], text)


def find_matches(text: str, detectors: tuple[Detector, ...] = ALL_DETECTORS) -> list[tuple[str, str]]:
    """[(kind, matched text)] for every detector hit (a phone pair of patterns may both report 'phone')."""
    text, _ = _shield(text)
    hits: list[tuple[str, str]] = []
    for det in detectors:
        hits.extend((det.kind, m.group(0)) for m in det.pattern.finditer(text))
    return hits


def count_matches(text: str, detectors: tuple[Detector, ...] = ALL_DETECTORS) -> dict[str, int]:
    counts: dict[str, int] = {}
    for kind, _ in find_matches(text, detectors):
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def redact(text: str, detectors: tuple[Detector, ...] = ALL_DETECTORS) -> tuple[str, dict[str, int]]:
    """Replace every hit with a [REDACTED_<KIND>] token. Returns (text, {kind: count}); never logs content."""
    text, saved = _shield(text)
    counts: dict[str, int] = {}
    for det in detectors:
        text, n = det.pattern.subn(det.token, text)
        if n:
            counts[det.kind] = counts.get(det.kind, 0) + n
    return _unshield(text, saved), counts


def find_injection(text: str) -> list[str]:
    return [p.pattern for p in EVIDENCE_INJECTION_PATTERNS if p.search(text)]


def find_prompt_leak(text: str) -> list[str]:
    return [m for m in PROMPT_LEAK_MARKERS if m.lower() in text.lower()]
