"""Deterministic caller phrases for the Phase 2 gym demo."""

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


def wants_gym_cancel(text: str) -> bool:
    value = text or ""
    return bool(_GYM.search(value) and _CANCEL.search(value))


def wants_stop_task(text: str) -> bool:
    value = text or ""
    if _KEEP_TASK.search(value):
        return False
    return bool(_STOP.search(value))


def wants_status(text: str) -> bool:
    return bool(_STATUS.search(text or ""))


_RECHECK = re.compile(
    r"\b("
    r"check again"
    r"|call (?:the gym )?again"
    r"|confirm with the gym"
    r"|check with the gym"
    r")\b",
    re.IGNORECASE,
)


def wants_recheck(text: str) -> bool:
    return bool(_RECHECK.search(text or ""))
