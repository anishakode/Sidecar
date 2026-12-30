"""Northline Gym: the mock company Sidecar calls in the judged demo.

The same menu text feeds the live Twilio phone tree and the text simulator.
"""

from __future__ import annotations

import hashlib
import random
from collections import OrderedDict
from dataclasses import dataclass

COMPANY_NAME = "Northline Gym"
WELCOME = "Thank you for calling Northline Gym. Calls may be recorded for training."
BACK_KEY = "*"
BACK_LINE = "To go back to the main menu, press star."
INVALID_LINE = "Sorry, that is not a valid option."
NO_INPUT_LINE = "Sorry, I did not receive a choice."
RETURN_LINE = "Returning to the menu."

HOLD_INTRO = (
    "Thank you. Our member services team are all busy right now. "
    "Please hold, and we will be with you shortly."
)
HOLD_SECONDS = 6
QUEUE_LINE = "You are now number two in the queue. To keep your place, press {key}."
QUEUE_WRONG = "Sorry, that was not the right key."
QUEUE_TIMEOUT = "We did not receive a response, so we will end this call. Goodbye."
QUEUE_THANKS = "Thank you. You are next in the queue."
QUEUE_SECONDS = 4

REP_NAME = "Sam"
REP_GREETING = (
    "Hi, you are through to Sam at Northline Gym member services. "
    "How can I help today?"
)
REP_HINTS = (
    "Sidecar,AI assistant,cancel,membership,date of birth,Morgan,Alex Morgan,"
    "decline,accept,the offer,reference number,repeat,one moment"
)


@dataclass(frozen=True)
class Option:
    id: str
    spoken: str
    target: str


NODES: dict[str, tuple[str, tuple[Option, ...]]] = {
    "main": (
        "",
        (
            Option("hours", "For opening hours", "info:hours"),
            Option("class", "To cancel a class booking", "info:class"),
            Option("membership", "For membership and billing", "node:membership"),
            Option("training", "For personal training", "info:training"),
        ),
    ),
    "membership": (
        "Membership and billing.",
        (
            Option("details", "To update your details", "info:details"),
            Option("freeze", "To freeze your membership", "info:freeze"),
            Option("cancel", "To cancel your membership", "hold"),
        ),
    ),
}

INFO: dict[str, str] = {
    "hours": "Northline Gym is open from 6 in the morning to 10 at night, every day.",
    "class": "Class bookings can be cancelled in the Northline app.",
    "training": "Personal training sessions can be booked at the front desk.",
    "details": "You can update your details in the Northline app.",
    "freeze": "Memberships can be frozen for up to three months in the Northline app.",
}


@dataclass(frozen=True)
class GymLayout:
    """Key assignments for one gym call. Shuffled so nothing can be hard-wired."""

    keys: dict[str, dict[str, Option]]
    queue_key: str

    def options(self, node: str) -> list[tuple[str, Option]]:
        return sorted(self.keys[node].items(), key=lambda item: item[0])

    def menu_line(self, node: str) -> str:
        intro, _options = NODES[node]
        parts = [intro] if intro else []
        parts.extend(f"{option.spoken}, press {key}." for key, option in self.options(node))
        if node != "main":
            parts.append(BACK_LINE)
        return " ".join(parts)

    def resolve(self, node: str, digits: str) -> str | None:
        key = (digits or "").strip()[:1]
        if node != "main" and key == BACK_KEY:
            return "node:main"
        option = self.keys.get(node, {}).get(key)
        return option.target if option else None

    def key_for(self, node: str, option_id: str) -> str:
        for key, option in self.keys[node].items():
            if option.id == option_id:
                return key
        raise KeyError(option_id)

    def queue_line(self) -> str:
        return QUEUE_LINE.format(key=self.queue_key)


def make_layout(seed: str | int | None, *, shuffle: bool = True) -> GymLayout:
    if seed is None or not shuffle:
        rng = None
    else:
        digest = hashlib.sha256(str(seed).encode("utf-8")).hexdigest()
        rng = random.Random(int(digest[:16], 16))
    keys: dict[str, dict[str, Option]] = {}
    for node, (_intro, options) in NODES.items():
        ordered = list(options)
        if rng is not None:
            rng.shuffle(ordered)
        keys[node] = {str(index + 1): option for index, option in enumerate(ordered)}
    queue_key = str(rng.randint(1, 9)) if rng is not None else "1"
    return GymLayout(keys=keys, queue_key=queue_key)


class LayoutBook:
    """Remember each gym call's layout across its webhook requests."""

    def __init__(self, *, shuffle: bool = True, limit: int = 200) -> None:
        self.shuffle = shuffle
        self._limit = limit
        self._by_call: OrderedDict[str, GymLayout] = OrderedDict()

    def get(self, call_sid: str | None) -> GymLayout:
        if not call_sid:
            return make_layout(None, shuffle=False)
        layout = self._by_call.get(call_sid)
        if layout is None:
            layout = make_layout(call_sid, shuffle=self.shuffle)
            self._by_call[call_sid] = layout
            while len(self._by_call) > self._limit:
                self._by_call.popitem(last=False)
        return layout
