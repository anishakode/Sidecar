"""Normalize Sidecar replies so they stay honest and short enough to speak."""

from __future__ import annotations

import re

HONEST_CAPABILITY = (
    "Right now I can only talk with you and explain how Sidecar works. "
    "I cannot look up numbers, place a company call, or press menu keys yet."
)

_MARKDOWN = re.compile(r"[*_`#]+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_OVERCLAIM = re.compile(
    r"\b("
    r"find(?:ing)? (?:the )?(?:right )?(?:direct )?phone numbers?"
    r"|look(?:ing)? up (?:a |the |your )?(?:phone )?numbers?"
    r"|giv(?:e|ing) you tips"
    r"|i can (?:dial|place|press|navigate|wait on hold)"
    r"|i(?:'ll| will) (?:dial|place a call|call them|press)"
    r")\b",
    re.IGNORECASE,
)
_NEGATED_CLAIM = re.compile(
    r"\b(?:cannot|can't|can not|unable to|not able to)\b[\w\s,]{0,48}"
    r"\b(?:find|look up|give|dial|place|press|navigate|wait)\b",
    re.IGNORECASE,
)


def normalize_spoken(text: str) -> str:
    """Return at most two spoken sentences, and reject Phase 1 overclaims."""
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
