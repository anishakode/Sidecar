"""Text-only gym calls: Sidecar's brain against the same menus and representative.

Run:  python -m app.simulator --runs 20            (rule-based brain, no API use)
      python -m app.simulator --runs 6 --llm      (Gemini brain, free-tier calls)
      python -m app.simulator --noise             (speech-to-text style errors)
"""

from __future__ import annotations

import argparse
import random
import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field

from app.agent import HOLD_LINE_TO_COMPANY, TaskAgent
from app.company import (
    INFO,
    INVALID_LINE,
    HOLD_INTRO,
    QUEUE_THANKS,
    QUEUE_TIMEOUT,
    QUEUE_WRONG,
    REP_GREETING,
    RETURN_LINE,
    WELCOME,
    make_layout,
)
from app import pharmacy
from app.crm import MockCRM
from app.goals import GOALS
from app.rep import GymRep

_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


class GymLineSim:
    """The Northline Gym line as text: menus, hold, queue key, then Sam."""

    def __init__(self, seed: int, crm: MockCRM, *, split: bool = False) -> None:
        self.layout = make_layout(seed)
        self.rep = GymRep(crm)
        self.node = "main"
        self.stage = "menu"
        self.split = split
        self.outbox: deque[str] = deque()
        self.wrong_presses = 0
        self._emit(f"{WELCOME} {self.layout.menu_line('main')}")

    def _emit(self, text: str) -> None:
        if self.split:
            for sentence in re.split(r"(?<=[.?!])\s+", text):
                if sentence:
                    self.outbox.append(sentence)
        else:
            self.outbox.append(text)

    def press(self, key: str) -> None:
        if self.stage in {"menu", "queue"}:
            self.outbox.clear()
        if self.stage == "menu":
            target = self.layout.resolve(self.node, key)
            if target is None:
                self.wrong_presses += 1
                self._emit(f"{INVALID_LINE} {self.layout.menu_line(self.node)}")
            elif target.startswith("node:"):
                self.node = target.split(":", 1)[1]
                self._emit(self.layout.menu_line(self.node))
            elif target.startswith("info:"):
                self.wrong_presses += 1
                self._emit(f"{INFO[target.split(':', 1)[1]]} {RETURN_LINE} {self.layout.menu_line(self.node)}")
            elif target == "hold":
                self.stage = "hold"
                self._emit(HOLD_INTRO)
        elif self.stage == "queue":
            if key == self.layout.queue_key:
                self.stage = "connecting"
                self._emit(QUEUE_THANKS)
            else:
                self.wrong_presses += 1
                self._emit(f"{QUEUE_WRONG} {self.layout.queue_line()}")

    def say(self, text: str, *, fragments: bool = False) -> None:
        """Sidecar speaks to Sam. With fragments, Sam's speech-to-text hears it in pieces."""
        if self.stage != "rep":
            return
        pieces = [p for p in re.split(r"(?<=[,.?!])\s+", text) if p] if fragments else [text]
        for piece in pieces:
            reply = self.rep.on_heard(piece)
            if reply is not None:
                self._emit(reply.say)
                if reply.end:
                    self.stage = "ended"
                    return

    def advance(self) -> None:
        if self.stage == "hold":
            self.stage = "queue"
            self._emit(self.layout.queue_line())
        elif self.stage == "queue":
            self.stage = "ended"
            self._emit(QUEUE_TIMEOUT)
        elif self.stage == "connecting":
            self.stage = "rep"
            self._emit(REP_GREETING)
        elif self.stage == "rep":
            reply = self.rep.on_silence()
            if reply is not None:
                self._emit(reply.say)
                if reply.end:
                    self.stage = "ended"
        else:
            self.stage = "ended"


class PharmacyLineSim(GymLineSim):
    """The Riverside Pharmacy line as text: menu, keypad entry, then Priya."""

    def __init__(self, seed: int, crm: MockCRM, *, split: bool = False) -> None:
        self.layout = pharmacy.make_pharmacy_layout(seed)  # type: ignore[assignment]
        self.rep = pharmacy.Pharmacist(crm)  # type: ignore[assignment]
        self.stage = "menu"
        self.split = split
        self.outbox = deque()
        self.wrong_presses = 0
        self.misses = 0
        self._emit(f"{pharmacy.WELCOME} {self.layout.menu_line()}")  # type: ignore[call-arg]

    def press(self, key: str) -> None:
        menu = self.layout.menu_line()  # type: ignore[call-arg]
        if self.stage in {"menu", "entry"}:
            self.outbox.clear()
        if self.stage == "menu":
            target = self.layout.resolve(key)  # type: ignore[call-arg]
            if target is None:
                self.wrong_presses += 1
                self._emit(f"{pharmacy.INVALID_LINE} {menu}")
            elif target.startswith("info:"):
                self.wrong_presses += 1
                self._emit(f"{pharmacy.INFO[target.split(':', 1)[1]]} {pharmacy.RETURN_LINE} {menu}")
            else:
                self.stage = "entry"
                self._emit(pharmacy.ENTRY_LINE)
        elif self.stage == "entry":
            if key.rstrip("#") == pharmacy.DEMO_RX:
                self.stage = "connecting"
                self._emit(pharmacy.ENTRY_OK)
                return
            self.misses += 1
            if self.misses >= 3:
                self.stage = "ended"
                self._emit(f"{pharmacy.ENTRY_WRONG} Goodbye.")
            else:
                self._emit(f"{pharmacy.ENTRY_WRONG} {pharmacy.ENTRY_LINE}")

    def advance(self) -> None:
        if self.stage == "connecting":
            self.stage = "rep"
            self._emit(pharmacy.PHARMACIST_GREETING)
        elif self.stage == "entry":
            self.stage = "ended"
            self._emit(pharmacy.ENTRY_TIMEOUT)
        else:
            super().advance()


@dataclass
class SimUser:
    details: list[str]
    decisions: list[str]

    def answer(self, question: str, *, offer: bool = False) -> str:
        if (offer or "offer" in question.lower()) and self.decisions:
            return self.decisions.pop(0) if len(self.decisions) > 1 else self.decisions[0]
        if self.details:
            return self.details.pop(0) if len(self.details) > 1 else self.details[0]
        return "I am not sure."


@dataclass(frozen=True)
class Scenario:
    name: str
    details: tuple[str, ...]
    decisions: tuple[str, ...]
    expected: str
    company: str = "gym"
    detail: str = ""


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("decline the offer", ("Alex Morgan, 14th of March 1990",), ("No thanks, just cancel it.",), "cancelled"),
    Scenario("take the offer", ("It's Alex Morgan. Born March 14, 1990.",), ("Oh, half price? Yes, I'll take that.",), "kept_with_offer"),
    Scenario(
        "wrong birthday first",
        ("Alex Morgan, 15th of March 1990", "Sorry, it's the 14th of March 1990, Alex Morgan."),
        ("No, cancel it please.",),
        "cancelled",
    ),
    Scenario("details in words", ("alex morgan fourteenth of march nineteen ninety",), ("no",), "cancelled"),
    Scenario(
        "unsure about the offer first",
        ("Alex Morgan, 14/03/1990",),
        ("Hmm, what does that mean?", "No, I still want to cancel."),
        "cancelled",
    ),
    Scenario("name first, then birthday", ("Alex Morgan.", "03/14/1990."), ("No, just cancel it.",), "cancelled"),
    Scenario("yes, cancel", ("Alex Morgan, 14th of March in 1990",), ("Yes, please cancel my membership.",), "cancelled"),
    Scenario("don't cancel", ("Alex Morgan, 14 March 1990",), ("Don't cancel it.",), "kept_with_offer"),
    Scenario("unsure of details first", ("I don't know.", "Alex Morgan, 14 March 1990"), ("Okay, cancel.",), "cancelled"),
    Scenario(
        "US style date",
        ("My name is Alex Morgan, and the date of birth is 03/14/1990.",),
        ("Yes, I'll take the offer.",),
        "kept_with_offer",
    ),
)


def _refill(name: str, details: tuple[str, ...], decisions: tuple[str, ...], slot: str) -> Scenario:
    return Scenario(name, details, decisions, "refill_booked", "pharmacy", slot)


PHARMACY_SCENARIOS: tuple[Scenario, ...] = (
    _refill("refill tomorrow", ("It's 482913.",), ("Tomorrow morning, please.",), "tomorrow morning"),
    _refill("refill today", ("4 8 2 9 1 3",), ("Today is fine.",), "this afternoon"),
    _refill("number in words", ("four eight two nine one three",), ("The second one.",), "tomorrow morning"),
    _refill("wrong number first", ("482931", "Sorry, 482913."), ("This afternoon.",), "this afternoon"),
    _refill("short number first", ("4829", "482913"), ("Not today, tomorrow.",), "tomorrow morning"),
    _refill("unsure of the time", ("482913",), ("I'm not sure.", "Tomorrow."), "tomorrow morning"),
    _refill("grouped digits", ("My prescription number is 482-913.",), ("I'll take the earliest.",), "this afternoon"),
)


def stt_noise(text: str, rng: random.Random) -> str:
    """Make text look like phone speech-to-text: lower case, lost commas, digits as words."""
    value = text
    if rng.random() < 0.5:
        value = value.lower()
    if rng.random() < 0.5:
        value = value.replace(",", "")
    if rng.random() < 0.5:
        value = re.sub(r"\b(\d)\b", lambda m: _WORDS[int(m.group(1))], value)
    return value


@dataclass
class SimResult:
    scenario: str
    seed: int
    passed: bool
    outcome: str
    expected: str
    heard_reference: str
    real_reference: str
    steps: int
    wrong_presses: int
    questions: int
    llm_calls: int
    llm_failures: int
    guard_hits: list[str] = field(default_factory=list)
    transcript: list[tuple[str, str]] = field(default_factory=list)
    reason: str = ""


def run_scenario(
    scenario: Scenario,
    seed: int,
    *,
    llm=None,
    noise: bool = False,
    max_steps: int = 80,
) -> SimResult:
    rng = random.Random(seed)
    crm = MockCRM(rng=random.Random(seed))
    line_type = PharmacyLineSim if scenario.company == "pharmacy" else GymLineSim
    line = line_type(seed, crm, split=noise and rng.random() < 0.5)
    agent = TaskAgent(goal=GOALS[scenario.company], llm=llm)
    user = SimUser(list(scenario.details), list(scenario.decisions))
    questions = 0
    steps = 0
    reason = ""
    while steps < max_steps and not agent.finished:
        steps += 1
        if line.outbox:
            heard = line.outbox.popleft()
            if noise:
                heard = stt_noise(heard, rng)
            while agent.person_seen and line.outbox and not agent.company_turn_complete(heard):
                more = line.outbox.popleft()
                heard = f"{heard} {stt_noise(more, rng) if noise else more}"
            decision = agent.on_company(heard)
        elif agent.awaiting_question:
            question = agent.awaiting_question
            decision = agent.on_answer(user.answer(question, offer=agent.is_offer_question(question)))
        elif line.stage == "ended":
            reason = "the company line ended"
            break
        else:
            line.advance()
            continue

        if decision.action == "press":
            line.press(decision.digits)
        elif decision.action == "say":
            line.say(decision.say, fragments=noise and rng.random() < 0.5)
        elif decision.action == "ask_user":
            questions += 1
            if agent.person_seen and decision.tell_company_to_hold:
                line.say(HOLD_LINE_TO_COMPANY)
        elif decision.action == "done":
            if decision.say:
                line.say(decision.say)
        elif decision.action == "fail":
            reason = f"Sidecar gave up: {decision.note}"
    else:
        if not agent.finished:
            reason = reason or "too many steps"

    real = line.rep.reference or ""
    outcome = agent.result_outcome if agent.finished else ""
    passed = (
        agent.finished
        and outcome == scenario.expected
        and line.rep.outcome == scenario.expected
        and agent.result_reference == real
        and bool(real)
    )
    if passed and scenario.detail:
        booked = getattr(line.rep, "slot", "")
        if booked != scenario.detail or agent.result_detail != scenario.detail:
            passed = False
            reason = f"pickup {booked or 'none'}, reported {agent.result_detail or 'none'}, wanted {scenario.detail}"
    if not passed and not reason:
        if outcome != scenario.expected:
            reason = f"outcome {outcome or 'none'}, wanted {scenario.expected}"
        elif agent.result_reference != real:
            reason = f"heard reference {agent.result_reference or 'none'}, real {real or 'none'}"
    return SimResult(
        scenario=scenario.name,
        seed=seed,
        passed=passed,
        outcome=outcome,
        expected=scenario.expected,
        heard_reference=agent.result_reference,
        real_reference=real,
        steps=steps,
        wrong_presses=line.wrong_presses,
        questions=questions,
        llm_calls=agent.llm_calls,
        llm_failures=agent.llm_failures,
        guard_hits=list(agent.guard_hits),
        transcript=list(agent.transcript),
        reason=reason,
    )


def run_many(
    runs: int, *, llm=None, noise: bool = False, delay: float = 0.0, start_seed: int = 1, scenarios: tuple[Scenario, ...] = SCENARIOS
) -> list[SimResult]:
    results: list[SimResult] = []
    for index in range(runs):
        scenario = scenarios[index % len(scenarios)]
        results.append(run_scenario(scenario, start_seed + index, llm=llm, noise=noise))
        if delay and index + 1 < runs:
            time.sleep(delay)
    return results


def _report(results: list[SimResult], *, verbose: bool) -> str:
    passed = sum(1 for r in results if r.passed)
    lines = [
        f"Passed {passed} of {len(results)} simulated company calls.",
        "",
        "| # | Scenario | Seed | Result | Outcome | Reference heard / real | Wrong presses | Questions | Gemini calls (failed) | Guard fixes |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for index, r in enumerate(results, start=1):
        lines.append(
            f"| {index} | {r.scenario} | {r.seed} | {'pass' if r.passed else 'FAIL: ' + r.reason} | "
            f"{r.outcome or '-'} | {r.heard_reference or '-'} / {r.real_reference or '-'} | "
            f"{r.wrong_presses} | {r.questions} | {r.llm_calls} ({r.llm_failures}) | {len(r.guard_hits)} |"
        )
    if verbose:
        for index, r in enumerate(results, start=1):
            lines.append("")
            lines.append(f"## Run {index}: {r.scenario} (seed {r.seed})")
            for role, text in r.transcript:
                lines.append(f"- {role}: {text}")
            for hit in r.guard_hits:
                lines.append(f"- GUARD: {hit}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=0)
    parser.add_argument("--company", choices=("gym", "pharmacy", "both"), default="both")
    parser.add_argument("--llm", action="store_true", help="use Gemini for decisions")
    parser.add_argument("--noise", action="store_true", help="add speech-to-text style errors")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between runs, for free-tier limits")
    parser.add_argument("--pace", type=float, default=4.5, help="minimum seconds between Gemini requests")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    llm = None
    if args.llm:
        from app.agent_llm import GeminiDecider
        from app.config import load_settings

        settings = load_settings()
        if not settings.google_api_key:
            print("GOOGLE_API_KEY is not set.", file=sys.stderr)
            return 2
        llm = GeminiDecider(
            settings.google_api_key,
            settings.agent_model,
            settings.gemini_model,
            min_interval=args.pace,
        )

    scenarios = {"gym": SCENARIOS, "pharmacy": PHARMACY_SCENARIOS, "both": SCENARIOS + PHARMACY_SCENARIOS}[args.company]
    results = run_many(
        args.runs or len(scenarios), llm=llm, noise=args.noise, delay=args.delay, start_seed=args.seed, scenarios=scenarios
    )
    print(_report(results, verbose=args.verbose))
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
