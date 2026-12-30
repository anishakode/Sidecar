"""Sam, the scripted Northline Gym representative on the mock company line.

Sam verifies the member, makes a retention offer, and only then acts. The
script is rule-based so the company side behaves the same on every call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.company import COMPANY_NAME, REP_GREETING
from app.crm import Member, MockCRM
from app.numbers import parse_date, spoken_digits
from app.offers import ACCEPT, DECLINE, mentions_offer_choice, offer_choice

_CANCEL = re.compile(r"\bcancel", re.I)
_AI_DISCLOSED = re.compile(
    r"\b(ai|a\.i\.|artificial intelligence|virtual assistant|automated assistant|digital assistant)\b",
    re.I,
)
_WAIT = re.compile(
    r"\b(one moment|a moment|just a moment|bear with me|hold on|hang on|"
    r"check(?:ing)? (?:that |this )?with|let me check|one sec|just a sec|still here|"
    r"give me a (?:moment|second|sec))\b",
    re.I,
)
_REPEAT = re.compile(
    r"\b(repeat|say (?:that|it) again|again please|didn'?t catch|did not catch|pardon)\b",
    re.I,
)
_PROCEED = re.compile(r"\b(?:go ahead|proceed)\b", re.I)
_DONE = re.compile(
    r"\b(nothing else|that'?s all|that is all|that'?s everything|that is everything|"
    r"no,? thank|no thanks|goodbye|bye|all good|that'?s it)\b",
    re.I,
)


_NAME_PHRASE = re.compile(r"\b(?:name is|name's|member is|member's name is)\s+[A-Za-z]+", re.I)
_CAPITAL_PAIR = re.compile(r"\b[A-Z][a-z]+\s+[A-Z][a-z]+\b")
_NOT_A_NAME = re.compile(
    r"\b(Northline|Gym|Sidecar|Sam|Hi|Hello|Thanks|Thank|The|My|January|February|March|April|May|June|"
    r"July|August|September|October|November|December|Monday|Tuesday|Wednesday|Thursday|Friday|"
    r"Saturday|Sunday|Flex)\b"
)


def _name_given(text: str) -> bool:
    if _NAME_PHRASE.search(text or ""):
        return True
    return bool(_CAPITAL_PAIR.search(_NOT_A_NAME.sub("x", text or "")))
_STATE_QUESTION = {
    "greet": "How can I help today?",
    "verify": "Can I take the member's full name and date of birth, please?",
    "offer": "Would they like the half price offer, or should I cancel the membership?",
    "closing": "Is there anything else I can help with?",
}


def _words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text or ""))


@dataclass
class RepReply:
    say: str
    end: bool = False


@dataclass
class GymRep:
    crm: MockCRM
    state: str = "greet"
    surname: str | None = None
    first: str = ""
    dob: date | None = None
    member: Member | None = None
    attempts: int = 0
    reference: str | None = None
    outcome: str | None = None
    disclosed_ai: bool = False
    last_say: str = REP_GREETING
    closing_prompts: int = 0
    patience_prompts: int = 0
    unmatched_name: bool = False
    heard: list[str] = field(default_factory=list)
    turn: list[str] = field(default_factory=list)

    def _reply(self, say: str, *, end: bool = False) -> RepReply:
        self.last_say = say
        self.turn.clear()
        if end:
            self.state = "ended"
        return RepReply(say=say, end=end)

    def on_heard(self, text: str) -> RepReply | None:
        """Sam's reply to what the caller said, or None while their sentence still seems unfinished."""
        heard = (text or "").strip()
        if not heard or self.state == "ended":
            return None
        self.heard.append(heard)
        self.turn.append(heard)
        self.patience_prompts = 0
        so_far = " ".join(self.turn)
        if _AI_DISCLOSED.search(so_far):
            self.disclosed_ai = True
        if _REPEAT.search(so_far) and self.state != "closing":
            return self._reply(self.last_say)
        handler = getattr(self, f"_on_{self.state}")
        return handler(so_far)

    def on_silence(self) -> RepReply | None:
        """Called by the line when the caller has gone quiet."""
        if self.state == "ended":
            return None
        if self.turn:
            return self._reply(f"Sorry, I did not quite get that. {_STATE_QUESTION.get(self.state, '')}".strip())
        self.patience_prompts += 1
        if self.patience_prompts == 1:
            return RepReply("Hello, are you still there?")
        return self._reply(
            "I have not heard anything, so I will end the call now. Goodbye.",
            end=True,
        )

    def _on_greet(self, heard: str) -> RepReply:
        if _CANCEL.search(heard):
            self.state = "verify"
            prefix = "Thanks for letting me know you are an AI assistant. " if self.disclosed_ai else ""
            self._absorb(heard)
            if self.surname and self.dob:
                return self._check_member(prefix)
            return self._reply(
                prefix
                + "I can help with cancelling. Can I take the member's full name and date of birth, please?"
            )
        if _WAIT.search(heard):
            return self._reply("No problem.")
        if _words(heard) < 20 and not heard.rstrip().endswith("?"):
            return None
        return self._reply("Sorry, I did not quite get that. How can I help today?")

    def _absorb(self, heard: str) -> None:
        surname = self.crm.find_surname(heard)
        if surname:
            self.surname = surname
            first = self.crm.first_name_given(heard, surname)
            if first:
                self.first = first
        dob = parse_date(heard)
        if dob:
            self.dob = dob

    def _on_verify(self, heard: str) -> RepReply | None:
        before = (self.surname, self.dob)
        self._absorb(heard)
        if not self.surname and _name_given(heard):
            self.unmatched_name = True
        if self.surname and self.dob:
            return self._check_member("")
        if self.dob and self.unmatched_name:
            return self._mismatch()
        if (self.surname, self.dob) != before:
            if self.surname:
                return self._reply("Thanks. And the date of birth?")
            return self._reply("Thanks. And the member's full name?")
        if _WAIT.search(heard):
            return self._reply("Of course, take your time.")
        if self.unmatched_name:
            return self._reply("Thanks. And the date of birth?")
        if _words(heard) < 8:
            return None
        return self._reply("Sorry, I need the member's full name and date of birth to find the account.")

    def _mismatch(self) -> RepReply:
        self.attempts += 1
        self.surname = None
        self.first = ""
        self.dob = None
        self.unmatched_name = False
        if self.attempts >= 3:
            return self._reply(
                "I am sorry, I cannot verify the account, so I cannot make changes today. "
                "Please ask the member to contact us directly. Goodbye.",
                end=True,
            )
        return self._reply(
            "I am sorry, I cannot find a member with that name and date of birth. "
            "Could you check the details for me?"
        )

    def _check_member(self, prefix: str) -> RepReply:
        member = self.crm.match(self.surname or "", self.dob) if self.dob else None
        if member is None or not self.crm.first_name_matches(member.surname, self.first):
            reply = self._mismatch()
            if prefix and not reply.end:
                return self._reply(prefix + reply.say)
            return reply
        self.member = member
        self.state = "offer"
        return self._reply(
            f"{prefix}Thanks, I have found {member.first}'s account, on the {member.plan} plan "
            f"at {member.price_spoken} a month. Before I cancel, we can offer {member.offer_spoken}. "
            "Would they like to take that offer, or shall I go ahead and cancel?"
        )

    def _on_offer(self, heard: str) -> RepReply:
        choice = offer_choice(heard, bare=False)
        accept, decline = choice == ACCEPT, choice == DECLINE
        if not choice and mentions_offer_choice(heard):
            return self._reply(
                "Sorry, just to be sure, would they like the offer, or should I cancel the membership?"
            )
        if decline:
            return self._finish("cancelled")
        if accept:
            return self._finish("kept_with_offer")
        if _WAIT.search(heard):
            return self._reply("Sure, take your time.")
        if _words(heard) < 6 and not _PROCEED.search(heard):
            return None
        return self._reply(
            "Sorry, would they like the half price offer, or should I cancel the membership?"
        )

    def _finish(self, outcome: str) -> RepReply:
        assert self.member is not None
        self.outcome = outcome
        self.reference = self.crm.issue_reference(outcome, self.member)
        code = spoken_digits(self.reference)
        self.state = "closing"
        if outcome == "cancelled":
            body = (
                "No problem. I have cancelled the membership, and there will be no further payments. "
                f"Your cancellation reference is {code}. That is {code}."
            )
        else:
            body = (
                "Great, I have applied the offer, and the membership stays active. "
                f"Your reference for the offer is {code}. That is {code}."
            )
        return self._reply(body + " Is there anything else I can help with?")

    def _on_closing(self, heard: str) -> RepReply:
        if _REPEAT.search(heard) or re.search(r"\breference\b", heard, re.I):
            code = spoken_digits(self.reference or "")
            return self._reply(f"Of course. The reference is {code}. That is {code}.")
        if _DONE.search(heard) or re.search(r"\bthank", heard, re.I):
            return self._reply(f"Thanks for calling {COMPANY_NAME}. Goodbye.", end=True)
        self.closing_prompts += 1
        if self.closing_prompts >= 2:
            return self._reply(f"Thanks for calling {COMPANY_NAME}. Goodbye.", end=True)
        return self._reply("Is there anything else I can help with today?")

    def _on_ended(self, heard: str) -> RepReply | None:
        return None
