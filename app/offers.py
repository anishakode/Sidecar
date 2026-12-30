"""Read whether someone accepted or declined a retention offer."""

from __future__ import annotations

import re

ACCEPT = "accept"
DECLINE = "decline"

_OFFER_NOUN = r"(?:offer|deal|discount|half price|half-price|that|it|this|the months|months)"
_NEG = r"(?:not|never|don['’]?t|do not|doesn['’]?t|does not|won['’]?t|will not|wouldn['’]?t|would not|didn['’]?t|did not|no longer)"
_GAP = r"(?:\s+(?:want|wants|like|likes|wish|wishes|need|needs|going|to|really|just|still|please|think|i|they|we|you|should|rather|would|be|interested|in)){0,5}\s+"

_FILLER = re.compile(r"\b(?:no problem|no worries|no rush|not a problem|no doubt|why not|no matter)\b", re.I)
_UNSURE = re.compile(
    r"\b(?:not sure|unsure|don['’]?t know|do not know|dunno|no idea|maybe|perhaps|let me think|"
    r"what does that mean|what do you mean|i['’]?m thinking|hold on|wait)\b",
    re.I,
)

# Each pattern is consumed in order, so a negated phrase is never read as its positive form.
_PHRASES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (choice, re.compile(pattern, re.I))
    for choice, pattern in (
        (ACCEPT, _NEG + _GAP + r"cancel(?:l?ing|l?ed|lation)?\b"),
        (ACCEPT, r"\binstead of cancel+ing\b|\brather than cancel(?:l?ing)?\b|\bwithout cancel+ing\b"),
        (DECLINE, _NEG + _GAP + r"(?:take|accept|keep|want|have|go with|go for|proceed with|go ahead with)\s+(?:the\s+|that\s+|this\s+|your\s+|their\s+|my\s+)?(?:" + _OFFER_NOUN + r"|membership)\b"),
        (DECLINE, _NEG + _GAP + r"(?:accept|take|keep)\b"),
        (DECLINE, r"\b(?:decline[sd]?|declining|refuse[sd]?|reject(?:s|ed)?|turn(?:s|ed|ing)? (?:it |that |the offer )?down|"
                  r"not interested|pass on (?:it|that|the offer)|i['’]?ll pass|without the offer|forget the offer|"
                  r"never mind(?: the offer| that)?|skip (?:it|that|the offer))\b"),
        (ACCEPT, r"\b(?:take|takes|taking|accept|accepts|accepted|accepting|go with|go for|go ahead with|proceed with|"
                 r"apply|have|like|want|wants|choose|chose|prefer)\s+(?:the\s+|that\s+|this\s+|your\s+|their\s+|a\s+)?"
                 r"(?:half[- ]price\s+)?(?:offer|deal|discount|half[- ]price)\b"),
        (ACCEPT, r"\b(?:keep|keeps|keeping|kept|stay with|stay on|remain on)\s+(?:the\s+|my\s+|their\s+|his\s+|her\s+|it|that|this|membership)\b"),
        (ACCEPT, r"\b(?:i['’]?ll|we['’]?ll|they['’]?ll|i will|they will|i['’]?d|let['’]?s|please|to|just|would like to|will)\s+(?:take|accept)\b"),
        (ACCEPT, r"\b(?:take|accept) (?:it|that|this)\b|\baccept(?:s|ed)?\b|\bhappy with (?:the offer|that|it)\b"),
        (DECLINE, r"\bcancel(?:s|led|ed|ling|ing|lation)?\b|\b(?:end|close|terminate|quit|get rid of) (?:it|my membership|the membership|their membership)\b"),
        (ACCEPT, r"\b(?:stay|staying)\b"),
    )
)

_BARE_YES = re.compile(r"\b(?:yes|yeah|yep|yup|sure|ok(?:ay)?|alright|all right|sounds good|go for it|please do|fine|absolutely|definitely)\b", re.I)
_BARE_NO = re.compile(r"\b(?:no|nope|nah|no thanks|no thank you|not really|i['’]?d rather not|rather not)\b", re.I)


def offer_choice(text: str, *, bare: bool = True) -> str:
    """ACCEPT, DECLINE, or "" when the words are unclear or say both.

    With bare=False a plain yes or no is not enough, which suits speech relayed to the company.
    """
    value = _FILLER.sub(" ", text or "")
    if bare and _UNSURE.search(value):
        return ""
    found: set[str] = set()
    for choice, pattern in _PHRASES:
        if pattern.search(value):
            found.add(choice)
            value = pattern.sub(" ", value)
    if len(found) == 1:
        return found.pop()
    if found or not bare:
        return ""
    yes, no = bool(_BARE_YES.search(value)), bool(_BARE_NO.search(value))
    if yes == no:
        return ""
    return ACCEPT if yes else DECLINE


def mentions_offer_choice(text: str) -> bool:
    value = _FILLER.sub(" ", text or "")
    return any(pattern.search(value) for _choice, pattern in _PHRASES)
