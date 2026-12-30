"""Riverside Pharmacy: the second mock company Sidecar calls.

A say-or-press menu, keypad entry of a prescription number, and Priya, a
scripted pharmacist who asks which pickup time suits.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections import OrderedDict
from dataclasses import dataclass, field

from app.crm import DEMO_MEMBERS, MockCRM
from app.numbers import spoken_digits
from app.offers import pick_option
from app.rep import RepReply, _AI_DISCLOSED, _DONE, _REPEAT, _WAIT, _words

PHARMACY_NAME = "Riverside Pharmacy"
WELCOME = "Welcome to Riverside Pharmacy."
NO_INPUT_LINE = "Sorry, I did not receive a choice."
INVALID_LINE = "Sorry, that is not a valid option."
RETURN_LINE = "Returning to the menu."
ENTRY_LINE = "Please enter your six digit prescription number on the keypad, then press hash."
ENTRY_WRONG = "Sorry, I cannot find a prescription with that number."
ENTRY_OK = "Thank you. Connecting you to a pharmacist."
ENTRY_TIMEOUT = "We did not receive a prescription number, so we will end this call. Goodbye."
HOLD_SECONDS = 2
MENU_TIMEOUT_SECONDS = 10
ENTRY_TIMEOUT_SECONDS = 90
RX_DIGITS = 6

DEMO_RX = "482913"
DEMO_PATIENT = "Alex Morgan"

OPTIONS: tuple[tuple[str, str, str], ...] = (
    ("hours", "opening hours", "info:hours"),
    ("refill", "prescription refills", "entry"),
    ("vaccines", "vaccinations", "info:vaccines"),
    ("delivery", "prescription deliveries", "info:delivery"),
)
INFO: dict[str, str] = {
    "hours": "Riverside Pharmacy is open from 9 in the morning to 6 in the evening.",
    "vaccines": "Vaccinations are booked online at the Riverside website.",
    "delivery": "Deliveries are arranged at the counter.",
}

PHARMACIST_GREETING = "Hello, you are through to Priya at Riverside Pharmacy. How can I help?"
PHARMACIST_HINTS = "Sidecar,AI assistant,refill,prescription,collect,collection,pickup,today,tomorrow,morning,afternoon,reference,one moment"

SLOTS: tuple[tuple[str, str], ...] = (
    ("today", "this afternoon"),
    ("tomorrow", "tomorrow morning"),
)


@dataclass(frozen=True)
class PharmacyLayout:
    keys: dict[str, tuple[str, str, str]]

    def menu_line(self) -> str:
        return " ".join(f"Say or press {key} for {label}." for key, (_id, label, _t) in sorted(self.keys.items()))

    def resolve(self, digits: str) -> str | None:
        option = self.keys.get((digits or "").strip()[:1])
        return option[2] if option else None

    def key_for(self, option_id: str) -> str:
        return next(key for key, option in self.keys.items() if option[0] == option_id)


def make_pharmacy_layout(seed: str | int | None, *, shuffle: bool = True) -> PharmacyLayout:
    ordered = list(OPTIONS)
    if seed is not None and shuffle:
        digest = hashlib.sha256(f"pharmacy:{seed}".encode()).hexdigest()
        random.Random(int(digest[:16], 16)).shuffle(ordered)
    return PharmacyLayout(keys={str(i + 1): option for i, option in enumerate(ordered)})


class PharmacyBook:
    def __init__(self, *, shuffle: bool = True, limit: int = 200) -> None:
        self.shuffle = shuffle
        self._limit = limit
        self._by_call: OrderedDict[str, PharmacyLayout] = OrderedDict()
        self._misses: OrderedDict[str, int] = OrderedDict()

    def get(self, call_sid: str | None) -> PharmacyLayout:
        if not call_sid:
            return make_pharmacy_layout(None, shuffle=False)
        layout = self._by_call.get(call_sid)
        if layout is None:
            layout = self._by_call[call_sid] = make_pharmacy_layout(call_sid, shuffle=self.shuffle)
            while len(self._by_call) > self._limit:
                self._by_call.popitem(last=False)
        return layout

    def miss(self, call_sid: str) -> int:
        self._misses[call_sid] = self._misses.get(call_sid, 0) + 1
        while len(self._misses) > self._limit:
            self._misses.popitem(last=False)
        return self._misses[call_sid]


_REFILL = re.compile(r"\b(refill|re-fill|prescription|repeat|medication|medicine|collect|pick ?up|order)\b", re.I)
_PATIENT = DEMO_MEMBERS[0]


@dataclass
class Pharmacist:
    crm: MockCRM
    state: str = "greet"
    reference: str | None = None
    outcome: str | None = None
    slot: str = ""
    disclosed_ai: bool = False
    last_say: str = PHARMACIST_GREETING
    patience_prompts: int = 0
    closing_prompts: int = 0
    turn: list[str] = field(default_factory=list)

    def _reply(self, say: str, *, end: bool = False) -> RepReply:
        self.last_say = say
        self.turn.clear()
        if end:
            self.state = "ended"
        return RepReply(say=say, end=end)

    def on_heard(self, text: str) -> RepReply | None:
        heard = (text or "").strip()
        if not heard or self.state == "ended":
            return None
        self.turn.append(heard)
        self.patience_prompts = 0
        so_far = " ".join(self.turn)
        if _AI_DISCLOSED.search(so_far):
            self.disclosed_ai = True
        if self.state == "slot" and _REPEAT.search(so_far) and not re.search(r"repeat prescription", so_far, re.I):
            return self._reply(self.last_say)
        return getattr(self, f"_on_{self.state}")(so_far)

    def on_silence(self) -> RepReply | None:
        if self.state == "ended":
            return None
        if self.turn:
            question = {"greet": "How can I help?", "slot": self._slot_question()}.get(self.state, "Is there anything else?")
            return self._reply(f"Sorry, I did not quite get that. {question}")
        self.patience_prompts += 1
        if self.patience_prompts == 1:
            return RepReply("Hello, are you still there?")
        return self._reply("I have not heard anything, so I will end the call now. Goodbye.", end=True)

    def _slot_question(self) -> str:
        return f"Would they like to collect it {SLOTS[0][1]} or {SLOTS[1][1]}?"

    def _on_greet(self, heard: str) -> RepReply | None:
        if _REFILL.search(heard):
            self.state = "slot"
            prefix = "Thanks for letting me know. " if self.disclosed_ai else ""
            return self._reply(f"{prefix}I can see the prescription for {DEMO_PATIENT}. {self._slot_question()}")
        if _WAIT.search(heard):
            return self._reply("No problem.")
        if _words(heard) < 20 and not heard.rstrip().endswith("?"):
            return None
        return self._reply("Sorry, I did not quite get that. How can I help?")

    def _on_slot(self, heard: str) -> RepReply | None:
        chosen = pick_option(heard, tuple(label for _id, label in SLOTS))
        if chosen:
            self.slot = chosen
            self.outcome = "refill_booked"
            self.reference = self.crm.issue_reference(self.outcome, _PATIENT)
            code = spoken_digits(self.reference)
            self.state = "closing"
            return self._reply(
                f"I have booked the refill for collection {chosen}. "
                f"Your reference is {code}. That is {code}. Is there anything else?"
            )
        if _WAIT.search(heard):
            return self._reply("Of course, take your time.")
        if _words(heard) < 6:
            return None
        if _REFILL.search(heard) and not re.search(r"\b(?:collect|pick)", heard, re.I):
            self.turn.clear()
            return None
        return self._reply(f"Sorry, just to be sure. {self._slot_question()}")

    def _on_closing(self, heard: str) -> RepReply:
        if _REPEAT.search(heard) or re.search(r"\breference\b", heard, re.I):
            code = spoken_digits(self.reference or "")
            return self._reply(f"Of course. The reference is {code}. That is {code}.")
        if _DONE.search(heard) or re.search(r"\bthank", heard, re.I) or self.closing_prompts:
            return self._reply(f"Thanks for calling {PHARMACY_NAME}. Goodbye.", end=True)
        self.closing_prompts += 1
        return self._reply("Is there anything else?")

    def _on_ended(self, heard: str) -> None:
        return None
