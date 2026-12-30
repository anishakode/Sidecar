"""The tasks Sidecar can do. Each one is a description the shared brain follows."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.offers import ACCEPT, DECLINE, offer_choice, pick_option


@dataclass(frozen=True)
class Choice:
    """Something the company offers that only the caller may decide."""

    trigger: str
    question: str
    again: str
    kind: str = "offer"
    lines: tuple[tuple[str, str], ...] = ()
    options: str = ""
    relay: str = "My client would like {choice}."
    repeat: str = r"\boffer\b"

    def options_in(self, text: str) -> tuple[str, ...]:
        if not self.options:
            return ()
        found: tuple[str, ...] = ()
        for match in re.finditer(self.options, text or "", re.I):
            pair = tuple(re.sub(r"\s+", " ", part).strip(" ,.;?!").lower() for part in match.groups())
            if all(pair) and pair[0] != pair[1]:
                found = pair
        return found

    def read(self, text: str, options: tuple[str, ...] = (), *, bare: bool = True) -> str:
        if self.kind == "offer":
            return offer_choice(text, bare=bare)
        return pick_option(text, options)

    def line_for(self, choice: str) -> str:
        return dict(self.lines).get(choice) or self.relay.format(choice=choice)


@dataclass(frozen=True)
class KeypadEntry:
    """A number the phone system asks to have typed on the keypad."""

    name: str
    trigger: str
    digits: int


@dataclass(frozen=True)
class Goal:
    company: str
    task: str
    caller_phrase: str
    menu_keywords: tuple[tuple[str, int], ...]
    outcomes: tuple[tuple[str, str], ...]
    opening_line: str
    id: str = "gym"
    short: str = "gym"
    ask: str = ""
    results: tuple[tuple[str, str], ...] = ()
    receipts: tuple[tuple[str, str], ...] = ()
    choice: Choice | None = None
    entry: KeypadEntry | None = None
    mismatch_question: str = "They could not find an account with those details. Can you check them for me?"
    result_detail: str = ""
    hints: str = ""

    def result_for(self, outcome: str, detail: str = "") -> str:
        template = dict(self.results).get(outcome, "{company} confirmed it is done.")
        return _fill(template, self.company, detail)

    def receipt_for(self, outcome: str, detail: str = "") -> str:
        template = dict(self.receipts).get(outcome, "{company} (demo) confirmed your request.")
        return _fill(template, self.company, detail)


def _fill(template: str, company: str, detail: str) -> str:
    text = template.format(company=company, detail=detail)
    return re.sub(r"\s+([.,])", r"\1", re.sub(r"\s+", " ", text)).strip()


GYM_CANCEL = Goal(
    company="Northline Gym",
    task=(
        "Cancel the client's Northline Gym membership. The client may change "
        "their mind if the gym makes an offer, and that is their decision."
    ),
    caller_phrase="cancel your membership",
    menu_keywords=(
        ("cancel your membership", 6),
        ("cancel membership", 6),
        ("membership", 3),
        ("member services", 3),
        ("cancel", 1),
        ("billing", 1),
        ("account", 1),
        ("class", -4),
        ("booking", -3),
        ("opening hours", -3),
        ("training", -2),
        ("freeze", -2),
        ("update", -2),
    ),
    outcomes=(
        (
            "kept_with_offer",
            r"applied the offer|membership stays active|reference for the offer",
        ),
        (
            "cancelled",
            r"(?:i have|i've|has been|is now|have now|been) cancel+ed|cancel+ed the membership|cancellation reference is",
        ),
    ),
    opening_line="My client would like to cancel their gym membership.",
    id="gym",
    short="gym",
    ask="I can call the demo gym and cancel the membership. Do you want me to do that?",
    results=(
        ("kept_with_offer", "You kept the membership with their offer."),
        ("cancelled", "{company} cancelled your membership."),
    ),
    receipts=(
        ("kept_with_offer", "{company} (demo) kept your membership with their offer."),
        ("cancelled", "{company} (demo) cancelled your membership."),
    ),
    choice=Choice(
        trigger=r"\b(we can offer|can offer you|offer you|discount|half price|would they like|would you like to (?:take|keep)|instead\?)",
        question="They are offering {offer}. Do you want to take the offer, or should I still cancel?",
        again="Sorry, do you want to take the offer, or should I still cancel?",
        lines=(
            (ACCEPT, "My client would like to take the offer."),
            (DECLINE, "My client would like to decline the offer and go ahead with the cancellation."),
        ),
    ),
    mismatch_question="They could not find a member with those details. Can you check your full name and date of birth?",
    hints=(
        "Northline Gym,press,membership and billing,cancel your membership,class booking,"
        "keep your place,queue,star,member services,date of birth,offer,half price,"
        "cancelled,reference,anything else"
    ),
)

PHARMACY_REFILL = Goal(
    company="Riverside Pharmacy",
    task=(
        "Refill the client's prescription at Riverside Pharmacy. The phone system asks for the "
        "prescription number on the keypad, and the client chooses when to collect it."
    ),
    caller_phrase="refill your prescription",
    menu_keywords=(
        ("refill", 6),
        ("repeat prescription", 6),
        ("prescription", 3),
        ("pharmacist", 2),
        ("deliver", -5),
        ("vaccin", -4),
        ("opening hours", -4),
        ("hours", -2),
    ),
    outcomes=(
        (
            "refill_booked",
            r"(?:i have|i've|has been|have now|is) booked (?:the|your|their) refill|booked the refill for collection",
        ),
    ),
    opening_line="My client would like to refill their prescription.",
    id="pharmacy",
    short="pharmacy",
    ask="I can call the demo pharmacy and refill your prescription. Do you want me to do that?",
    results=(("refill_booked", "{company} booked your refill for collection {detail}."),),
    receipts=(("refill_booked", "{company} (demo) booked your refill for collection {detail}."),),
    choice=Choice(
        kind="options",
        trigger=r"\b(?:collect|pick (?:it )?up|collection|pick ?up)\b[^.?!]*\bor\b",
        options=r"\b(?:collect(?: it)?|pick(?: it)? up|collection)\s*,?\s+([^.?!,]{2,40}?)\s*,?\s+or\s+([^.?!,]{2,40}?)(?:[.?!,]|$)",
        question="They can have it ready {options}. Which would you like?",
        again="Sorry, which would you like, {options}?",
        relay="My client would like to collect it {choice}.",
        repeat=r"\b(?:collect|collection|pick ?up)\b",
    ),
    entry=KeypadEntry(
        name="prescription number",
        trigger=r"\b(?:enter|key in|type|input)\b[^.?!]*\bprescription\b",
        digits=6,
    ),
    mismatch_question="They could not find that prescription. Can you check the details for me?",
    result_detail=r"\bfor collection\s*,?\s+([^.?!]{2,40}?)(?:[.?!]|,?\s+your reference|$)",
    hints="Riverside Pharmacy,prescription,refill,refills,press,hash,Priya,collect,collection,this afternoon,tomorrow morning,reference",
)

GOALS: dict[str, Goal] = {goal.id: goal for goal in (GYM_CANCEL, PHARMACY_REFILL)}


def goal_for_outcome(outcome: str) -> Goal:
    for goal in GOALS.values():
        if outcome in dict(goal.results):
            return goal
    return GYM_CANCEL
