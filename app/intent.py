"""Deterministic caller phrases for the Sidecar gym demo."""

from __future__ import annotations

import re

_GYM = re.compile(r"\b(gym|membership|northline)\b", re.IGNORECASE)
_CANCEL = re.compile(
    r"\b(cancel|cancellation|end my|stop my membership|close my)\b",
    re.IGNORECASE,
)
_STOP = re.compile(
    r"\b("
    r"stop(?: the| this| that| my)?(?: \w+)? call"
    r"|stop calling"
    r"|hang up(?: the)?(?: gym)?(?: call)?"
    r"|never mind"
    r"|cancel that"
    r"|stop the gym"
    r"|don['’]?t call"
    r"|do not call"
    r")\b",
    re.IGNORECASE,
)
_KEEP_TASK = re.compile(
    r"\b(?:do not|don['’]?t|dont|never|not)\b(?:\s+\w+){0,4}\s+"
    r"(?:hang up|stop(?: the| this| that| my)?(?: \w+)? call|stop calling|stop the gym|cancel that)\b",
    re.IGNORECASE,
)
_KEEP_GOING = re.compile(
    r"\b("
    r"keep going"
    r"|keep waiting"
    r"|stay on(?: the)?(?: gym)?(?: line| call)?"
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


def wants_gym_cancel(text: str) -> bool:
    value = text or ""
    return bool(_GYM.search(value) and _CANCEL.search(value))


def wants_stop_task(text: str) -> bool:
    value = text or ""
    if wants_keep_task(value):
        return False
    return bool(_STOP.search(value))


def wants_keep_task(text: str) -> bool:
    value = text or ""
    return bool(_KEEP_TASK.search(value) or _KEEP_GOING.search(value))


def wants_status(text: str) -> bool:
    return bool(_STATUS.search(text or ""))


_RECHECK = re.compile(
    r"\b("
    r"check again"
    r"|call (?:the gym )?again"
    r"|confirm with the gym"
    r"|check with the gym"
    r"|try the gym again"
    r"|try again"
    r")\b",
    re.IGNORECASE,
)


def wants_recheck(text: str) -> bool:
    return bool(_RECHECK.search(text or ""))


def wants_gym_help(text: str) -> bool:
    value = text or ""
    if (
        wants_gym_cancel(value)
        or wants_stop_task(value)
        or wants_keep_task(value)
        or wants_status(value)
        or wants_recheck(value)
    ):
        return False
    return bool(_GYM.search(value))


def wants_yes(text: str) -> bool:
    value = text or ""
    if _NO.search(value) and not _YES.search(value):
        return False
    return bool(_YES.search(value))
