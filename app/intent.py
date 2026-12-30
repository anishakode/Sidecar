"""Deterministic caller phrases for the Sidecar gym demo."""

from __future__ import annotations

import re

from app.offers import offer_choice

_GYM = re.compile(r"\b(gym|membership|northline)\b", re.IGNORECASE)
_CANCEL = re.compile(
    r"\b(cancel|cancellation|end my|stop my membership|close my)\b",
    re.IGNORECASE,
)
_STOP = re.compile(
    r"\b("
    r"stop(?: the| this| that| my)?(?: \w+)? call"
    r"|stop calling"
    r"|hang up(?: the)?(?: gym| pharmacy)?(?: call)?"
    r"|never mind"
    r"|cancel that"
    r"|stop the (?:gym|pharmacy)"
    r"|don['’]?t call"
    r"|do not call"
    r")\b",
    re.IGNORECASE,
)
_STOP_CALL = re.compile(
    r"\b(?:cancel|end|finish|quit|abort|drop|kill|disconnect)(?: the| this| that)?(?: \w+)? call\b"
    r"|\b(?:stop|abort)(?: it| that| this| now| please| everything)?\W*$",
    re.IGNORECASE,
)
_SOFT_STOP = re.compile(r"\b(?:never mind|cancel that)\b", re.IGNORECASE)
_KEEP_TASK = re.compile(
    r"\b(?:do not|don['’]?t|dont|never|not)\b(?:\s+\w+){0,4}\s+"
    r"(?:hang up|stop|cancel that|(?:cancel|end|finish|quit|abort|drop|kill|disconnect)(?: the| this| that)?(?: \w+)? call)\b",
    re.IGNORECASE,
)
_NOT_CANCEL = re.compile(
    r"\b(?:do not|don['’]?t|dont|doesn['’]?t|does not|never|not|no longer|won['’]?t|will not|shouldn['’]?t|should not|didn['’]?t|did not)\b"
    r"(?:\s+\w+){0,4}\s+(?:cancel|cancellation|end my|close my)\b",
    re.IGNORECASE,
)
_KEEP_GOING = re.compile(
    r"\b("
    r"keep going"
    r"|keep waiting"
    r"|stay on(?: the)?(?: gym| pharmacy)?(?: line| call)?"
    r"|carry on"
    r")\b",
    re.IGNORECASE,
)
_STATUS = re.compile(
    r"\b("
    r"status"
    r"|what(?:'s| is) happening"
    r"|what(?:'s| is) going on"
    r"|any update"
    r"|are you still"
    r"|how is it going"
    r"|did (?:it|they) (?:work|cancel)"
    r"|is it (?:done|cancelled|canceled)"
    r")\b",
    re.IGNORECASE,
)
_YES = re.compile(
    r"\b("
    r"yes"
    r"|yeah"
    r"|yep"
    r"|please do"
    r"|go ahead"
    r"|do it"
    r"|do that"
    r"|that(?:'s| is) right"
    r")\b",
    re.IGNORECASE,
)
_NO = re.compile(
    r"\b(no|nope|not now|don['’]?t|do not)\b",
    re.IGNORECASE,
)


_NOT_A_REQUEST = re.compile(
    r"^\s*(?:(?:so|and|okay|ok|hey|hi|um|uh)\W+)*"
    r"(?:did|was|were|has|have you|is|are|what|why|how|when|where|who|which|does|do you know|do i)\b"
    r"|\bno need\b|\bnot needed\b|\balready\b",
    re.IGNORECASE,
)
_HALT = re.compile(
    r"\b(?:stop|halt|pause|undo|reverse|forget)\s+(?:(?:my|the|this|that|a|your|about)\s+)*"
    r"(?:gym|membership|cancel\w*|prescription|refill|pharmacy|medication|medicine|meds|order|it)\b",
    re.IGNORECASE,
)


_POLITE = re.compile(r"^\s*(?:are you able to|is it possible (?:for you )?to|would it be possible to|how about you)\b", re.IGNORECASE)


def _not_a_request(value: str) -> bool:
    if _STOP_CALL.search(value):
        return True
    return bool(_NOT_A_REQUEST.search(_POLITE.sub("please", value)))


def wants_gym_cancel(text: str) -> bool:
    value = text or ""
    if _NOT_CANCEL.search(value) or _not_a_request(value):
        return False
    if _HALT.search(value) and not re.search(r"\bstop my membership\b", value, re.IGNORECASE):
        return False
    return bool(_GYM.search(value) and _CANCEL.search(value))


_PHARMACY = re.compile(r"\b(pharmacy|pharmacist|chemist|riverside|prescriptions?|medications?|medicines?|meds)\b", re.IGNORECASE)
_REFILL = re.compile(
    r"\b(refill(?:ed|ing)?|re-fill(?:ed)?|renew(?:ed)?|reorder(?:ed)?|re-order(?:ed)?|repeat prescription|(?<!in )order)\b",
    re.IGNORECASE,
)
_UNDO_REFILL = re.compile(
    r"\bcancel\w*\s+(?:(?:my|the|this|that|a|your)\s+)?(?:prescription|refill|pharmacy|medication|medicine|meds|order)\b"
    r"|\b(?:was|were|had been)\s+(?:re-?fill|renew|re-?order)\w*|\byesterday\b|\blast (?:week|month)\b",
    re.IGNORECASE,
)
_NOT_REFILL = re.compile(
    r"\b(?:do not|don['’]?t|dont|never|not|no longer|won['’]?t|will not|shouldn['’]?t|didn['’]?t)\b"
    r"(?:\s+\w+){0,4}\s+(?:refill|re-fill|renew|reorder|order)\b",
    re.IGNORECASE,
)


def wants_pharmacy_refill(text: str) -> bool:
    value = text or ""
    if _NOT_REFILL.search(value) or _not_a_request(value) or _HALT.search(value) or _UNDO_REFILL.search(value):
        return False
    return bool(_PHARMACY.search(value) and _REFILL.search(value))


def requested_task(text: str) -> str:
    """The id of the task the caller clearly asked for, or ""."""
    gym, pharmacy = wants_gym_cancel(text), wants_pharmacy_refill(text)
    if gym and pharmacy:
        return ""
    return "gym" if gym else "pharmacy" if pharmacy else ""


def mentioned_task(text: str) -> str:
    """The id of a task the caller mentioned without clearly asking for it."""
    if wants_gym_help(text):
        return "gym"
    value = text or ""
    if requested_task(value) or _NOT_REFILL.search(value) or wants_stop_task(value) or wants_keep_task(value):
        return ""
    if _UNDO_REFILL.search(value) or _HALT.search(value) or re.search(r"\bno need\b|\balready\b", value, re.IGNORECASE):
        return ""
    if wants_status(value) or wants_recheck(value):
        return ""
    return "pharmacy" if _PHARMACY.search(value) else ""


def wants_stop_task(text: str, *, answering: bool = False) -> bool:
    """True when the caller wants the company call stopped.

    While a question is open, "never mind" and "cancel that" are part of the answer.
    """
    value = (text or "").strip()
    if wants_keep_task(value):
        return False
    if answering:
        value = _SOFT_STOP.sub(" ", value)
    return bool(_STOP.search(value) or _STOP_CALL.search(value))


def wants_keep_task(text: str) -> bool:
    value = text or ""
    return bool(_KEEP_TASK.search(value) or _KEEP_GOING.search(value))


_END_CALL = re.compile(
    r"\b(?:"
    r"hang up(?: (?:the|this) call)?"
    r"|(?:end|finish|disconnect)(?: (?:the|this))? call"
    r")(?: now| please| then)*\W*$",
    re.IGNORECASE,
)
_GOODBYE = re.compile(
    r"\b(?:good ?bye|bye(?: bye)?)(?: now| then| sidecar)*\W*$",
    re.IGNORECASE,
)
_NOT_ENDING = re.compile(
    r"\b(?:do not|don['’]?t|dont|never|not|before|after|if|when|until|unless|should i|shall i|did|won['’]?t)\b"
    r"(?:\s+\w+){0,4}\s+(?:hang up|end|finish|disconnect|good ?bye|bye)\b"
    r"|\b(?:they|he|she|sam) (?:hang up|end|finish|disconnect)\b",
    re.IGNORECASE,
)


def wants_end_call(text: str) -> bool:
    """True when the caller asks Sidecar to end their own call."""
    value = (text or "").strip()
    if not (_END_CALL.search(value) or _GOODBYE.search(value)):
        return False
    if _NOT_ENDING.search(value) or wants_keep_task(value):
        return False
    return not (requested_task(value) or wants_recheck(value) or wants_status(value))


def wants_status(text: str) -> bool:
    return bool(_STATUS.search(text or ""))


_RECHECK = re.compile(
    r"\b("
    r"check again"
    r"|call (?:the (?:gym|pharmacy) )?again"
    r"|confirm with the (?:gym|pharmacy)"
    r"|check with the (?:gym|pharmacy)"
    r"|try the (?:gym|pharmacy) again"
    r"|try again"
    r")\b",
    re.IGNORECASE,
)


def wants_recheck(text: str) -> bool:
    return bool(_RECHECK.search(text or ""))


_REPEAT = re.compile(
    r"\b("
    r"what was that"
    r"|what did (?:you|they) say"
    r"|say (?:that|it) again"
    r"|repeat (?:that|it|the question|yourself)"
    r"|come again"
    r"|pardon"
    r"|(?:didn['’]?t|did not) (?:catch|hear|get) (?:that|it|you)"
    r")\b",
    re.IGNORECASE,
)


def wants_repeat(text: str) -> bool:
    return bool(_REPEAT.search(text or ""))


_RESULT_AGAIN = re.compile(
    r"\b(?:repeat|say|tell me|give me|what(?:['’]?s| is| was))\b[^.?!]*\b(?:reference|confirmation|result)\b"
    r"|\b(?:reference|confirmation)(?: number)?\b[^.?!]*\bagain\b",
    re.IGNORECASE,
)


def wants_result_again(text: str) -> bool:
    return wants_repeat(text) or bool(_RESULT_AGAIN.search(text or ""))


def wants_gym_help(text: str) -> bool:
    value = text or ""
    if (
        wants_gym_cancel(value)
        or _NOT_CANCEL.search(value)
        or wants_stop_task(value)
        or wants_keep_task(value)
        or wants_status(value)
        or wants_recheck(value)
    ):
        return False
    return bool(_GYM.search(value))


_QUESTION_START = re.compile(
    r"^\s*(?:what|why|how|who|when|where|which|can you|could you|would you|will you|"
    r"is it|is that|are they|are you|do they|does|did|should i|what's|whats)\b",
    re.IGNORECASE,
)
_DECISION = re.compile(
    r"\b(yes|yeah|yep|no|nope|cancel|take|keep|accept|decline|sure|okay|ok|go ahead|not interested)\b",
    re.IGNORECASE,
)
_DETAIL = re.compile(
    r"\d|\b(january|february|march|april|may|june|july|august|september|october|"
    r"november|december|born|name is|i'?m|it'?s|my)\b",
    re.IGNORECASE,
)


def is_answer(question: str, text: str, *, offer: bool = False, chosen: bool = False) -> bool:
    """True when the caller's words answer the company's question, not ask a new one."""
    value = (text or "").strip()
    if not value:
        return False
    if chosen:
        return True
    asks = value.endswith("?") or bool(_QUESTION_START.search(value))
    if offer or "offer" in (question or "").lower():
        if asks and not offer_choice(value, bare=False):
            return False
        return bool(_DECISION.search(value)) or not asks
    return bool(_DETAIL.search(value)) or not asks


def wants_yes(text: str) -> bool:
    value = re.sub(r"\bno (?:problem|worries)\b", " ", text or "", flags=re.IGNORECASE)
    if _NO.search(value) or re.search(r"\b(?:not|never|won['’]?t)\b", value, re.IGNORECASE):
        return False
    return bool(_YES.search(value))


def wants_retry(text: str) -> bool:
    """A clear yes to trying a failed company call again."""
    value = (text or "").strip()
    if wants_recheck(value) or requested_task(value):
        return True
    return wants_yes(value) and len(value.split()) <= 4
