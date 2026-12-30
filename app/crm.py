"""Mock member records for Northline Gym.

The reference code is created here, by the company side. Sidecar never reads
this module, so it can only report a code it actually heard on the call.
"""

from __future__ import annotations

import difflib
import random
import re
import time
from dataclasses import dataclass, field
from datetime import date


_NOT_FIRST_NAMES = frozenset(
    "is was am are be the a an and or of for to as by with says said say name named surname last family "
    "member client mr mrs ms miss mx dr sir madam it its that this yes no okay ok sure sorry thanks "
    "please um uh er well so just actually".split()
)


@dataclass(frozen=True)
class Member:
    first: str
    surname: str
    dob: date
    plan: str
    price_spoken: str
    offer_spoken: str


DEMO_MEMBERS: tuple[Member, ...] = (
    Member(
        first="Alex",
        surname="Morgan",
        dob=date(1990, 3, 14),
        plan="Flex monthly",
        price_spoken="25 pounds",
        offer_spoken="3 months at half price, so 12 pounds 50 a month",
    ),
)


@dataclass(frozen=True)
class IssuedReference:
    code: str
    outcome: str
    member: str
    issued_at: float


@dataclass
class MockCRM:
    members: tuple[Member, ...] = DEMO_MEMBERS
    issued: list[IssuedReference] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)

    def find_surname(self, text: str) -> str | None:
        words = re.findall(r"[a-z]+", (text or "").lower())
        for member in self.members:
            target = member.surname.lower()
            for word in words:
                if word == target:
                    return member.surname
                if len(word) >= 4 and difflib.SequenceMatcher(None, word, target).ratio() >= 0.8:
                    return member.surname
        return None

    def first_name_given(self, text: str, surname: str) -> str:
        """The first name spoken right before this surname, or "" if none was."""
        words = re.findall(r"[A-Za-z][A-Za-z'\-]*|[,.:;?!]", text or "")
        target = surname.lower()
        for before, word in zip(words, words[1:]):
            low = word.lower()
            if low != target and (len(low) < 4 or difflib.SequenceMatcher(None, low, target).ratio() < 0.8):
                continue
            name = before.lower()
            if name.isalpha() and len(name) > 1 and name not in _NOT_FIRST_NAMES:
                return name
        return ""

    def first_name_matches(self, surname: str, first: str) -> bool:
        if not first:
            return True
        for member in self.members:
            if member.surname.lower() == surname.lower():
                known = member.first.lower()
                return first == known or first.startswith(known) or difflib.SequenceMatcher(None, first, known).ratio() >= 0.6
        return False

    def match(self, surname: str, dob: date) -> Member | None:
        for member in self.members:
            if member.surname.lower() == surname.lower() and member.dob == dob:
                return member
        return None

    def issue_reference(self, outcome: str, member: Member) -> str:
        first = str(self.rng.randint(2, 9))
        rest = "".join(str(self.rng.randint(0, 9)) for _ in range(3))
        code = first + rest
        self.issued.append(
            IssuedReference(
                code=code,
                outcome=outcome,
                member=f"{member.first} {member.surname}",
                issued_at=time.time(),
            )
        )
        del self.issued[:-50]
        return code

    def was_issued(self, code: str, *, within_seconds: float = 1800) -> IssuedReference | None:
        cutoff = time.time() - within_seconds
        for record in reversed(self.issued):
            if record.code == code and record.issued_at >= cutoff:
                return record
        return None


crm = MockCRM()
