"""Write a readable conversation log after each live Sidecar call."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.prompts import WELCOME_GREETING

logger = logging.getLogger("sidecar.call_log")

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs" / "test-calls"
INDEX_HEADER = (
    "# Test-call index\n\n"
    "| Date | Call | Purpose | Result | File |\n"
    "|---|---|---|---|---|\n"
)

_PIPE = re.compile(r"\|")


@dataclass
class Turn:
    when: datetime
    speaker: str
    text: str
    note: str = ""
    kind: str = ""


@dataclass
class CallLog:
    call_sid: str
    started_at: datetime
    turns: list[Turn] = field(default_factory=list)
    gym_calls: int = 0
    company: str = "gym"
    heard_cancel: bool = False
    heard_status: bool = False
    heard_stop: bool = False
    heard_recheck: bool = False
    gym_finished: bool = False
    gym_stopped: bool = False
    gym_failed: bool = False
    asked: int = 0
    answered: int = 0
    outcome: str = ""
    sms_sent: bool = False
    gemini_decisions: int = 0
    guard_fixes: int = 0
    written_path: Path | None = None
    ended_at: datetime | None = None
    task: dict = field(default_factory=dict)
    receipt: dict = field(default_factory=dict)

    def add(self, speaker: str, text: str, note: str = "", when: datetime | None = None, kind: str = "") -> None:
        cleaned = (text or "").strip()
        if not cleaned and not note:
            return
        self.turns.append(
            Turn(
                when=when or datetime.now(),
                speaker=speaker,
                text=cleaned,
                note=note.strip(),
                kind=kind,
            )
        )

    def sidecar(self, text: str) -> None:
        self.add("Sidecar", text, kind="sidecar")

    def you(self, text: str) -> None:
        self.add("You", text, kind="caller")

    def gym(self, text: str) -> None:
        self.add(self.company.title(), text, kind="company")

    def sidecar_to_gym(self, text: str) -> None:
        self.add(f"Sidecar to {self.company}", text, kind="press" if text.startswith("Pressed ") else "to_company")

    def action(self, text: str) -> None:
        self.add("Sidecar", text.replace("the gym", f"the {self.company}").replace("The gym", f"The {self.company}"), kind="event")

    def decision(self, decision: object) -> None:
        action = getattr(decision, "action", "")
        source = getattr(decision, "source", "")
        note = getattr(decision, "note", "")
        guard = getattr(decision, "guard", "")
        if source == "gemini":
            self.gemini_decisions += 1
        if guard:
            self.guard_fixes += 1
        detail = f"{action} ({source})"
        if note:
            detail += f": {note}"
        if guard:
            detail += f". Guardrail: {guard}"
        self.add("Sidecar decided", detail, kind="guard" if guard else "decision")

    def note_interrupt(self, heard: str) -> None:
        heard_text = (heard or "").strip()
        for turn in reversed(self.turns):
            if turn.speaker != "Sidecar":
                continue
            if heard_text:
                turn.note = f"Interrupted. Heard only: {heard_text}"
            else:
                turn.note = "Interrupted before any words were heard."
            return

    def mark_gym_call(self, company: str = "gym") -> None:
        self.company = company
        self.gym_calls += 1
        self.action("Called the gym again." if self.gym_calls > 1 else "Called the gym.")

    def infer_purpose(self) -> str:
        if self.company == "pharmacy":
            return "Refill a prescription at the pharmacy"
        if self.heard_stop and not self.gym_finished:
            return "Stop during the gym call"
        if self.heard_status:
            return "Status during the gym call"
        if self.gym_calls > 1 or self.heard_recheck:
            return "Second gym request on the same call"
        if self.heard_cancel and self.heard_stop:
            return "Cancel, then stop after the gym result"
        if self.heard_cancel:
            return "Cancel gym membership"
        return "Live Sidecar call"

    def infer_result(self) -> str:
        if self.company == "pharmacy":
            if self.gym_finished:
                receipt = "Text receipt sent." if self.sms_sent else "No text receipt."
                return f"Pharmacy refill booked and Sidecar reported the result. Sidecar asked the caller {self.asked} time(s). {receipt}"
            if self.gym_stopped:
                return "Pharmacy call stopped before the refill finished."
            if self.gym_failed:
                return "Pharmacy call did not finish."
            return "Pharmacy call started. The caller hung up before a finished result."
        if self.gym_stopped and not self.gym_finished:
            return "Gym call stopped before the cancellation finished."
        if self.gym_finished and self.gym_calls > 1:
            return "More than one gym task finished on this call."
        if self.gym_finished:
            what = (
                "Caller kept the membership with the gym's offer"
                if self.outcome == "kept_with_offer"
                else "Gym cancellation finished"
            )
            extras = f" Sidecar asked the caller {self.asked} time(s)."
            extras += " Text receipt sent." if self.sms_sent else " No text receipt."
            return f"{what} and Sidecar reported the result.{extras}"
        if self.gym_failed:
            return "Gym call did not finish."
        if self.gym_calls:
            return "Gym call started. The caller hung up before a finished result."
        return "Call ended with no gym call."

    def render(self) -> str:
        stamp = self.started_at.strftime("%Y-%m-%d %H:%M")
        lines = [
            f"# Test call — {stamp}",
            "",
            f"**Purpose:** {self.infer_purpose()}.  ",
            f"**Result:** {self.infer_result()}",
            "",
            "## Conversation",
            "",
        ]
        for turn in self.turns:
            clock = turn.when.strftime("%H:%M:%S")
            lines.append(f"**{clock} — {turn.speaker}**  ")
            lines.append(turn.text or "(no words)")
            if turn.note:
                lines.append("")
                lines.append(turn.note)
            lines.append("")
        lines.extend(
            [
                "## Notes",
                "",
                "- This file was written automatically when the caller hung up.",
                "- Your lines are the words speech-to-text gave Sidecar.",
                f"- {self.company.title()} lines are the words Sidecar heard from the mock {self.company}.",
                f"- Gemini made {self.gemini_decisions} company-call decisions. "
                f"Guardrails changed {self.guard_fixes}.",
                "",
            ]
        )
        return "\n".join(lines)


class CallLogBook:
    """In-memory conversation logs for live calls."""

    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir or LOG_DIR
        self._by_sid: dict[str, CallLog] = {}
        self._recent: list[CallLog] = []

    def recent(self) -> list[CallLog]:
        """The latest calls started, newest first, including ones that have ended."""
        return list(reversed(self._recent))

    def start(self, call_sid: str) -> CallLog:
        existing = self._by_sid.get(call_sid)
        if existing is not None:
            return existing
        log = CallLog(call_sid=call_sid, started_at=datetime.now())
        log.sidecar(WELCOME_GREETING)
        self._by_sid[call_sid] = log
        self._recent.append(log)
        del self._recent[:-5]
        return log

    def get(self, call_sid: str | None) -> CallLog | None:
        if not call_sid:
            return None
        return self._by_sid.get(call_sid)

    def finish(self, call_sid: str | None) -> Path | None:
        log = self.get(call_sid)
        if log is None:
            return None
        if log.written_path is not None:
            return log.written_path
        log.you("Hung up.")
        log.ended_at = datetime.now()
        try:
            path = self._write(log)
        except Exception:
            logger.exception("could not write call log call_sid=%s", call_sid)
            self._by_sid.pop(call_sid or "", None)
            return None
        log.written_path = path
        self._by_sid.pop(call_sid or "", None)
        logger.info("wrote call log path=%s", path)
        return path

    def _write(self, log: CallLog) -> Path:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        path = self._unique_path(log.started_at)
        path.write_text(log.render(), encoding="utf-8")
        self._append_index(log, path)
        return path

    def _unique_path(self, started_at: datetime) -> Path:
        base = started_at.strftime("%Y-%m-%d-%H%M")
        path = self.log_dir / f"{base}-call.md"
        if not path.exists():
            return path
        stamped = started_at.strftime("%Y-%m-%d-%H%M%S")
        path = self.log_dir / f"{stamped}-call.md"
        if not path.exists():
            return path
        suffix = 2
        while True:
            candidate = self.log_dir / f"{stamped}-call-{suffix}.md"
            if not candidate.exists():
                return candidate
            suffix += 1

    def _append_index(self, log: CallLog, path: Path) -> None:
        index_path = self.log_dir / "INDEX.md"
        if not index_path.exists():
            index_path.write_text(INDEX_HEADER, encoding="utf-8")
        row = (
            f"| {log.started_at.strftime('%Y-%m-%d %H:%M')} "
            f"| Live call "
            f"| {_cell(log.infer_purpose())} "
            f"| {_cell(log.infer_result())} "
            f"| [{path.name}]({path.name}) |\n"
        )
        with index_path.open("a", encoding="utf-8") as handle:
            handle.write(row)


def _cell(value: str) -> str:
    return _PIPE.sub("/", value).replace("\n", " ").strip()


call_logs = CallLogBook()
