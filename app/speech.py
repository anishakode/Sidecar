"""Normalize Sidecar replies so they stay honest and short enough to speak."""

from __future__ import annotations

import re

HONEST_CAPABILITY = (
    "I can call the demo gym or the demo pharmacy, stay with you, and report back. "
    "I cannot look up company numbers or finish a real outside phone task yet."
)

_MARKDOWN = re.compile(r"[*_`#]+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_OVERCLAIM = re.compile(
    r"\b("
    r"find(?:ing)? (?:the )?(?:right )?(?:direct )?phone numbers?"
    r"|look(?:ing)? up (?:a |the |your )?(?:phone )?numbers?"
    r"|call(?:ing)? (?:any|every|a real) company"
    r"|real (?:bank|airline|insurance|company) line"
    r")\b",
    re.IGNORECASE,
)
_NEGATED_CLAIM = re.compile(
    r"\b(?:cannot|can't|can not|unable to|not able to)\b[\w\s,]{0,48}"
    r"\b(?:find|look up|call)\b",
    re.IGNORECASE,
)
_FALSE_TASK_STOP = re.compile(
    r"\b("
    r"i(?:'ve| have)? stopped"
    r"|i hung up"
    r"|stopped the (?:gym |zoom |pharmacy )?call"
    r"|hung up the (?:gym |pharmacy )?call"
    r"|the call (?:has been |is |was )?stopped"
    r"|call is stopped"
    r")\b",
    re.IGNORECASE,
)


def normalize_spoken(text: str) -> str:
    """Return at most two spoken sentences, and reject unavailable claims."""
    cleaned = _MARKDOWN.sub("", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""

    sentences = [part.strip() for part in _SENTENCE_SPLIT.split(cleaned) if part.strip()]
    spoken = " ".join(sentences[:2]) if sentences else cleaned
    if _claims_unavailable(spoken):
        return HONEST_CAPABILITY
    return spoken


def _claims_unavailable(text: str) -> bool:
    remainder = _NEGATED_CLAIM.sub(" ", text)
    return bool(_OVERCLAIM.search(remainder))


_FALSE_LIVE_PERSON = re.compile(
    r"\b("
    r"agent"
    r"|representative"
    r"|pharmacist"
    r"|live person"
    r"|someone (?:is |has )?(?:on the line|answered|picked up)"
    r")\b",
    re.IGNORECASE,
)


def claims_live_task_stopped(text: str) -> bool:
    """True when a spoken reply claims a live gym call was stopped."""
    return bool(_FALSE_TASK_STOP.search(text or ""))


def claims_live_person(text: str) -> bool:
    """True when a spoken reply invents a person on the mock gym line."""
    return bool(_FALSE_LIVE_PERSON.search(text or ""))
