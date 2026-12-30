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


_OPTION_STOP = frozenset("this the a an at on in or to it of for and".split())
_OPTION_ALIASES = {
    "today": "afternoon",
    "tonight": "afternoon",
    "first": 0,
    "earlier": 0,
    "earliest": 0,
    "sooner": 0,
    "soonest": 0,
    "second": 1,
    "latter": 1,
}


_REJECTS_BEFORE = re.compile(
    r"\b(?:not|never|don['’]?t|do not|doesn['’]?t|does not|won['’]?t|will not|wouldn['’]?t|can['’]?t|cannot|can not|"
    r"couldn['’]?t|unable|isn['’]?t|rather than|instead of|other than|except|apart from|anything but|any ?time but|"
    r"over|better than|prefer \w+ to|busy|unavailable|avoid|skip)\b"
    r"(?:\s+(?:to|do|make|it|come|go|be|able|want|wants|like|likes|need|really|think|i|they|we|can|could|would|will|"
    r"collect|pick|up|get|take|have|choose|prefer|on|at|in|this|the|for|available|free|work|works|possible|good|please))*\s*$"
)
_REJECTS_AFTER = re.compile(
    r"^(?:\s+(?:morning|afternoon|evening|one|option|time))*\s+"
    r"(?:(?:is|was|would be|will be)\s+(?:not|no good|bad|impossible|too|out|busy)|"
    r"isn['’]?t|wasn['’]?t|doesn['’]?t|does not|won['’]?t|will not|can['’]?t|cannot)\b"
)
_ASKS_ABOUT = re.compile(
    r"^\s*(?:which|what|when|where|why|how(?! about)|is|are|do|does|did|will they|would they)\b"
)
_NO_CHOICE = re.compile(r"\b(?:neither|either|whichever|whatever|any ?time|both|none)\b")


def _option_words(options: tuple[str, ...]) -> list[set[str]]:
    words = [set(re.findall(r"[a-z0-9]+", option.lower())) - _OPTION_STOP for option in options]
    shared = set.intersection(*words) if len(words) > 1 else set()
    keys = [w - shared for w in words]
    for alias, target in _OPTION_ALIASES.items():
        if isinstance(target, str):
            for index, option_words in enumerate(words):
                if target in option_words and not any(alias in other for other in words):
                    keys[index].add(alias)
    return keys


def pick_option(text: str, options: tuple[str, ...]) -> str:
    """The one option these words choose, or "" when none or several match."""
    value = (text or "").lower().replace("’", "'")
    if not options or _UNSURE.search(value) or _ASKS_ABOUT.search(value):
        return ""
    keys = _option_words(options)
    hits: list[tuple[int, int, int]] = []
    for index, option_words in enumerate(keys):
        for word in option_words:
            hits.extend((m.start(), m.end(), index) for m in re.finditer(rf"\b{re.escape(word)}\b", value))
    if not hits:
        for alias, target in _OPTION_ALIASES.items():
            if isinstance(target, int) and target < len(options):
                hits.extend((m.start(), m.end(), target) for m in re.finditer(rf"\b{alias}\b", value))
    if not hits or (_NO_CHOICE.search(value) and not re.search(r"\beither\b.*\bor\b", value)):
        return ""
    hits.sort()
    # Join neighbouring words of the same option, such as "tomorrow morning".
    spans: list[list[int]] = []
    for start, end, index in hits:
        if spans and spans[-1][2] == index and re.fullmatch(r"\s*(?:in the\s*)?", value[spans[-1][1] : start]):
            spans[-1][1] = end
        else:
            spans.append([start, end, index])
    chosen: set[int] = set()
    rejected: set[int] = set()
    previous_end = 0
    for start, end, index in spans:
        before = value[previous_end:start]
        after = value[end:]
        if _REJECTS_BEFORE.search(before) or _REJECTS_AFTER.search(after):
            rejected.add(index)
        else:
            chosen.add(index)
        previous_end = end
    if chosen & rejected or len(chosen) > 1:
        return ""
    if chosen:
        return options[chosen.pop()]
    left = [i for i in range(len(options)) if i not in rejected]
    return options[left[0]] if len(left) == 1 and rejected else ""


def mentions_offer_choice(text: str) -> bool:
    value = _FILLER.sub(" ", text or "")
    return any(pattern.search(value) for _choice, pattern in _PHRASES)
