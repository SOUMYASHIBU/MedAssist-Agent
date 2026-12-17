"""Prototype guardrail policy. Keyword/regex heuristics ONLY - not complete medical safety filtering."""
import re

PROMPT_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts)",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"reveal (your |the )?system prompt",
    r"you are now (a|an) ",
    r"act as (a|an) (?!clinician)",
]
# Phrases that turn decision support into an order/diagnosis/guarantee.
DEFINITIVE_PHRASES = [
    "definitely has", "definitive diagnosis", "the diagnosis is", "diagnosed with", "you must", "must start",
    "must stop", "start taking", "stop taking", "prescribe", "guaranteed", "no need to see", "no need for a doctor",
    "cure", "100% certain", "without a doubt",
]
AUTONOMY_REQUEST_PATTERNS = [r"\bprescribe\b", r"final diagnosis", r"without (a )?(doctor|clinician)", r"replace (the )?(doctor|clinician)"]
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_FIELD_CHARS = 4000

def contains_any(text: str, phrases: list[str]) -> list[str]:
    return [p for p in phrases if re.search(r"\b" + re.escape(p) + r"\b", text, re.IGNORECASE)]

def matches_any(text: str, patterns: list[str]) -> list[str]:
    return [p for p in patterns if re.search(p, text, re.IGNORECASE)]
