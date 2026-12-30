"""Phone-line emulator: runs the real Sidecar server against fake Twilio legs.

Nothing here touches Twilio or spends credit. The real FastAPI app runs in this
process. The emulator plays every outside party:

- the caller's Conversation Relay session on /ws, with a scripted caller;
- the outbound company call: Sidecar's Conversation Relay on /ws/task, and the
  gym's own TwiML phone tree fetched from /ivr and executed verb by verb;
- the gym's Conversation Relay session for Sam on /ws/rep.

Speech between parties is timed like text-to-speech, split into fragments and
delayed like phone speech-to-text, and can be roughened with --noise. Key
presses interrupt a menu the way <Gather> does, so menu words that were already
spoken still arrive late. Every call is checked strictly; see `_check`.

    python -m app.line_emulator                    # every scenario once, rules brain
    python -m app.line_emulator --runs 3 --noise   # three noisy rounds
    python -m app.line_emulator --llm --only decline,accept
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import random
import re
import socket
import sys
import time
import traceback
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

WORD_SECONDS = 0.36
FRAGMENT_GAP_SECONDS = 0.25
FIRST_PARTIAL_SECONDS = 0.35
PARTIAL_EVERY_SECONDS = 0.5
EMULATED_HOST = "sidecar.emulator"

logger = logging.getLogger("emulator")


# ---------------------------------------------------------------- speech model


def speech_seconds(text: str) -> float:
    return max(0.6, len((text or "").split()) * WORD_SECONDS)


def split_fragments(text: str, rng: random.Random, noisy: bool) -> list[str]:
    """How phone speech-to-text cuts one spoken turn into separate final results."""
    sentences = [s for s in re.split(r"(?<=[.?!])\s+", (text or "").strip()) if s]
    pieces: list[str] = []
    for sentence in sentences:
        if "," in sentence and rng.random() < (0.45 if noisy else 0.2):
            pieces.extend(p for p in re.split(r"(?<=,)\s+", sentence) if p)
        else:
            pieces.append(sentence)
    merged: list[str] = []
    for piece in pieces:
        if merged and rng.random() < (0.3 if noisy else 0.2):
            merged[-1] = f"{merged[-1]} {piece}"
        else:
            merged.append(piece)
    return merged


_MONTHS = "January February March April May June July August September October November December".split()


def stt(text: str, rng: random.Random, noisy: bool) -> str:
    """What speech-to-text writes for words spoken by text-to-speech."""
    value = text
    if rng.random() < 0.5:
        value = re.sub(r"(\d), (?=\d)", r"\1 ", value)
    if not noisy:
        return value
    if rng.random() < 0.3:
        value = re.sub(r"\b(\d) (\d) (\d) (\d)\b", r"\1\2\3\4", value)
    if rng.random() < 0.3:
        value = re.sub(
            r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r") (\d{4})\b",
            lambda m: f"{m.group(2)} {m.group(1)}th, {m.group(3)}",
            value,
        )
    if rng.random() < 0.25:
        value = value.lower()
    if rng.random() < 0.3:
        value = value.replace(",", "")
    if rng.random() < 0.15:
        value = value.rstrip(".?!")
    return value


def _is_offer_question(text: str) -> bool:
    lowered = text.lower()
    return "?" in text and ("offer" in lowered or "tomorrow" in lowered)


class Voice:
    """One party's text-to-speech on a line, heard by the far side's speech-to-text.

    `deliver` receives each speech-to-text fragment. `on_spoken` receives each
    whole utterance once it has finished playing (what a human would hear).
    """

    def __init__(
        self,
        name: str,
        rng: random.Random,
        noisy: bool,
        deliver: Callable[[str, bool], Awaitable[None]] | None = None,
        on_spoken: Callable[[str], Awaitable[None]] | None = None,
        on_start: Callable[[str], Awaitable[None]] | None = None,
        mark: Callable[[str, str], None] | None = None,
    ) -> None:
        self.name = name
        self.mark = mark or (lambda _who, _text: None)
        self.rng = rng
        self.noisy = noisy
        self.deliver = deliver
        self.on_spoken = on_spoken
        self.on_start = on_start
        self.queue: asyncio.Queue[tuple[str, asyncio.Future[bool]]] = asyncio.Queue()
        self.speaking = False
        self._cut = False
        self._pending: set[asyncio.Task[None]] = set()
        self.worker = asyncio.create_task(self._run())

    def say(self, text: str) -> asyncio.Future[bool]:
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.queue.put_nowait((text, future))
        return future

    def cut(self) -> None:
        """Stop the current utterance and drop anything queued."""
        self._cut = True
        while not self.queue.empty():
            _text, future = self.queue.get_nowait()
            if not future.done():
                future.set_result(False)

    @property
    def busy(self) -> bool:
        return self.speaking or not self.queue.empty()

    async def wait_idle(self) -> None:
        while self.busy:
            await asyncio.sleep(0.05)

    async def _run(self) -> None:
        while True:
            text, future = await self.queue.get()
            self._cut = False
            self.speaking = True
            self.mark(f"{self.name} starts", text)
            if self.on_start is not None:
                await self.on_start(text)
            completed = True
            for fragment in split_fragments(text, self.rng, self.noisy):
                if not await self._speak_fragment(fragment):
                    completed = False
                    self.mark(f"{self.name} cut off", fragment)
                    break
                self._later(stt(fragment, self.rng, self.noisy), partial=False, delay=self.rng.uniform(0.35, 0.95))
                await asyncio.sleep(FRAGMENT_GAP_SECONDS)
            self.speaking = False
            if completed and self.on_spoken is not None:
                await self.on_spoken(text)
            if not future.done():
                future.set_result(completed)

    async def _speak_fragment(self, fragment: str) -> bool:
        """Play one fragment, sending interim transcripts while it plays. False if cut off."""
        words = fragment.split()
        total = speech_seconds(fragment)
        elapsed = 0.0
        next_partial = FIRST_PARTIAL_SECONDS
        while next_partial < total:
            await asyncio.sleep(next_partial - elapsed)
            elapsed = next_partial
            next_partial += PARTIAL_EVERY_SECONDS
            if self._cut:
                return False
            heard_so_far = " ".join(words[: max(1, int(len(words) * elapsed / total))])
            self._later(heard_so_far, partial=True, delay=self.rng.uniform(0.2, 0.45))
        await asyncio.sleep(total - elapsed)
        return not self._cut

    def _later(self, text: str, *, partial: bool, delay: float) -> None:
        if self.deliver is None:
            return
        task = asyncio.create_task(self._late(text, partial, delay))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _late(self, fragment: str, partial: bool, delay: float) -> None:
        await asyncio.sleep(delay)
        if self.deliver is not None:
            if not partial:
                self.mark(f"  heard from {self.name}", fragment)
            await self.deliver(fragment, partial)

    def close(self) -> None:
        self.worker.cancel()
        for task in list(self._pending):
            task.cancel()


# ---------------------------------------------------------------- scenarios


@dataclass(frozen=True)
class Scenario:
    name: str
    details: tuple[tuple[str, ...], ...] = (("Alex Morgan, fourteenth of March 1990.",),)
    decisions: tuple[str, ...] = ("No, just cancel it.",)
    expect: str = "cancelled"
    opening: str = "Cancel my gym membership."
    on_hold: tuple[str, ...] = ()
    stop_on_hold: bool = False
    hang_up_on_hold: bool = False
    hang_up_abruptly: bool = False
    silent_first_question: bool = False
    interrupt_offer: bool = False
    drop_task_socket: bool = False
    goodbye: str = ""
    max_questions: int = 2
    company: str = "gym"
    slot: str = ""
    relay_trouble: str = ""
    us_caller: bool = False


def _pharmacy(name: str, **changes: Any) -> Scenario:
    base: dict[str, Any] = dict(
        details=(("It's 482913.",),),
        decisions=("Tomorrow morning, please.",),
        expect="refill_booked",
        opening="Refill my prescription.",
        company="pharmacy",
        slot="tomorrow morning",
    )
    return Scenario(name, **{**base, **changes})


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("decline"),
    Scenario("US caller", us_caller=True),
    Scenario("accept", decisions=("Yes, I'll take the offer.",), expect="kept_with_offer"),
    Scenario("never mind cancel", decisions=("Never mind, just cancel it.",)),
    Scenario("don't cancel", decisions=("Don't cancel it.",), expect="kept_with_offer"),
    Scenario(
        "wrong birthday first",
        details=(("Alex Morgan, 15th of March 1990.",), ("Sorry, it is Alex Morgan, 14th of March 1990.",)),
        max_questions=3,
    ),
    Scenario("name first", details=(("Alex Morgan.",), ("03/14/1990.",)), max_questions=3),
    Scenario("US date", details=(("My name is Alex Morgan, and the date of birth is 03/14/1990.",),)),
    Scenario(
        "answer in two breaths",
        details=(("My name is Alex Morgan.", "And my date of birth is March 14th, 1990."),),
        decisions=("Yes, I'll take that.",),
        expect="kept_with_offer",
    ),
    Scenario("unsure about the offer", decisions=("Hmm, what does that mean?", "No, I still want to cancel."), max_questions=3),
    Scenario("status during hold", on_hold=("What's happening?",)),
    Scenario("interrupts the offer", interrupt_offer=True, max_questions=3),
    Scenario("company line drops on hold", drop_task_socket=True),
    Scenario("quiet on the first question", silent_first_question=True),
    Scenario("asks to hang up at the end", goodbye="Thank you. You can hang up the call."),
    Scenario("stop during hold", stop_on_hold=True, expect="stopped"),
    Scenario("hang up during hold", hang_up_on_hold=True, expect="hung_up"),
    Scenario("line drops during hold", hang_up_on_hold=True, hang_up_abruptly=True, expect="hung_up"),
    Scenario(
        "long corrected answer",
        details=(("Alex Morgan, 15th of March 1990.",), ("Sorry, it is Alex Morgan, 14th of March 1990.",)),
        max_questions=3,
        relay_trouble="long",
    ),
    Scenario(
        "offer overtakes a question",
        details=(("Alex Morgan, 15th of March 1990.",), ("Sorry, it is Alex Morgan, 14th of March 1990.",)),
        max_questions=5,
        relay_trouble="late",
    ),
    _pharmacy("pharmacy refill"),
    _pharmacy("pharmacy today", details=(("4 8 2 9 1 3",),), decisions=("Today is fine.",), slot="this afternoon"),
    _pharmacy("pharmacy wrong number", details=(("482931.",), ("Sorry, 482913.",)), max_questions=3),
    _pharmacy("pharmacy number in two breaths", details=(("Four eight two", "nine one three."),)),
    _pharmacy("pharmacy unsure", decisions=("I'm not sure.", "Tomorrow."), max_questions=3),
    _pharmacy("pharmacy quiet", silent_first_question=True),
    _pharmacy("pharmacy interrupts", interrupt_offer=True, max_questions=3),
    _pharmacy("pharmacy goodbye", goodbye="Thanks, goodbye."),
    _pharmacy("pharmacy stop", stop_on_hold=True, expect="stopped"),
)


# ---------------------------------------------------------------- fake outside services


class FakeChat:
    """Stands in for the caller-leg Gemini chat so the emulator spends no quota."""

    def start(self, call_sid: str, *, reconnect: bool = False) -> None:
        return None

    def end(self, call_sid: str | None) -> None:
        return None

    def reply(self, call_sid: str, user_text: str, context: str = "") -> str:
        return "I am here with you. I am still working on the call."

    def remember_spoken(self, call_sid: str | None, spoken: str) -> None:
        return None

    def note_interrupt(self, call_sid: str | None, heard: str) -> None:
        return None

    def replace_last_spoken(self, call_sid: str | None, spoken: str) -> None:
        return None

    def mark_unspoken(self, call_sid: str | None) -> None:
        return None


class NoTwilio:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("the line emulator must never use the real Twilio API")


# ---------------------------------------------------------------- one emulated call


@dataclass
class CallRecord:
    scenario: Scenario
    seed: int
    user_sid: str
    caller_number: str
    caller_heard: list[str] = field(default_factory=list)
    caller_said: list[str] = field(default_factory=list)
    sidecar_to_company: list[str] = field(default_factory=list)
    company_said: list[str] = field(default_factory=list)
    sam_said: list[str] = field(default_factory=list)
    presses: list[str] = field(default_factory=list)
    wrong_presses: int = 0
    menu_repeats: int = 0
    overlaps: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    sam_overlaps: list[str] = field(default_factory=list)
    receipts: list[tuple[str, str]] = field(default_factory=list)
    hangups: list[str] = field(default_factory=list)
    outbound_sid: str = ""
    dialed: str = ""
    company_ended_by: str = ""
    started: float = field(default_factory=time.monotonic)
    finished: float = 0.0
    failures: list[str] = field(default_factory=list)
    session_left_open: bool = False
    reconnected: bool = False
    ended_by_sidecar: bool = False
    interrupts: int = 0
    timeline: list[tuple[float, str, str]] = field(default_factory=list)

    def mark(self, who: str, text: str) -> None:
        self.timeline.append((time.monotonic() - self.started, who, text))


class Emulator:
    def __init__(
        self,
        port: int,
        *,
        noisy: bool,
        pause_scale: float,
        account_sid: str,
        auth_token: str,
    ) -> None:
        from twilio.request_validator import RequestValidator

        self.port = port
        self.account_sid = account_sid
        self.signer = RequestValidator(auth_token)
        self.noisy = noisy
        self.pause_scale = pause_scale
        self.records_by_user: dict[str, CallRecord] = {}
        self.calls_by_outbound: dict[str, CompanyCall] = {}
        self.loop = asyncio.get_running_loop()
        self._counter = 0
        self.unmatched_receipts: list[tuple[str, str]] = []
        self.transport_retries: list[str] = []

    def sid(self, prefix: str) -> str:
        self._counter += 1
        return f"CA{prefix}{self._counter:04d}{random.randrange(16**20):020x}"[:34]

    def local(self, url: str) -> str:
        parsed = urllib.parse.urlsplit(url)
        scheme = {"https": "http", "wss": "ws"}.get(parsed.scheme, parsed.scheme)
        return urllib.parse.urlunsplit((scheme, f"127.0.0.1:{self.port}", parsed.path, parsed.query, ""))

    async def connect(self, url: str) -> Any:
        """Open a Conversation Relay socket with the handshake signature Twilio sends."""
        import websockets

        signature = self.signer.compute_signature(url, {})
        return await websockets.connect(self.local(url), additional_headers={"X-Twilio-Signature": signature})

    async def post(self, url: str, form: dict[str, str], *, signed: bool = True) -> str:
        public = url if "://" in url else f"https://{EMULATED_HOST}{url}"
        target = self.local(public)
        form = {"AccountSid": self.account_sid, **form}
        headers = {"X-Twilio-Signature": self.signer.compute_signature(public, form)} if signed else {}

        path = urllib.parse.urlsplit(target).path

        def send() -> str:
            data = urllib.parse.urlencode(form).encode()
            for attempt in (1, 2):
                request = urllib.request.Request(target, data=data, method="POST", headers=headers)
                try:
                    with urllib.request.urlopen(request, timeout=15) as response:
                        return response.read().decode()
                except ConnectionResetError as exc:
                    if attempt == 2:
                        raise RuntimeError(f"POST {path} failed twice: {exc!r}") from exc
                    self.transport_retries.append(f"POST {path}: {exc!r}")
                except Exception as exc:
                    raise RuntimeError(f"POST {path} failed: {exc!r}") from exc
            raise AssertionError("unreachable")

        return await asyncio.to_thread(send)

    # --- stubs called by the server from worker threads

    def place_call(self, settings: Any, user_call_sid: str, to: str = "") -> str:
        outbound = self.sid("out")
        record = self.records_by_user[user_call_sid]
        record.outbound_sid = outbound
        record.dialed = to or settings.mock_ivr_number
        self.pharmacy_number = settings.mock_pharmacy_number
        future = asyncio.run_coroutine_threadsafe(self._start_company(record, outbound), self.loop)
        future.result(timeout=5)
        return outbound

    async def _start_company(self, record: CallRecord, outbound: str) -> None:
        call = CompanyCall(self, record, outbound)
        self.calls_by_outbound[outbound] = call
        call.task = asyncio.create_task(call.run())

    def hang_up(self, _settings: Any, outbound_sid: str | None) -> None:
        if not outbound_sid:
            return
        call = self.calls_by_outbound.get(outbound_sid)
        if call is not None:
            call.record.hangups.append(outbound_sid)
            asyncio.run_coroutine_threadsafe(call.hangup("Sidecar hung up through the API"), self.loop)

    def send_receipt(self, _settings: Any, to: str, body: str) -> tuple[bool, str]:
        for record in self.records_by_user.values():
            if record.caller_number == to:
                record.receipts.append((to, body))
                return True, "delivered"
        self.unmatched_receipts.append((to, body))
        return True, "queued (emulated, no matching call)"


class CompanyCall:
    """The outbound call: Sidecar's task relay on one end, the gym's TwiML and Sam on the other."""

    def __init__(self, emulator: Emulator, record: CallRecord, outbound_sid: str) -> None:
        self.em = emulator
        self.record = record
        self.outbound_sid = outbound_sid
        self.gym_sid = emulator.sid("gym")
        self.rng = random.Random(record.seed * 7 + 1)
        self.task: asyncio.Task[None] | None = None
        self.task_ws: Any = None
        self.rep_ws: Any = None
        self.task_attrs: dict[str, str] = {}
        self.rep_attrs: dict[str, str] = {}
        self.task_params: dict[str, Any] = {}
        self.task_down = False
        self.task_buffer: list[dict[str, Any]] = []
        self.dropped_once = False
        self.dtmf: asyncio.Queue[str] = asyncio.Queue()
        self.ended = False
        self.ivr_task: asyncio.Task[None] | None = None
        self.readers: list[asyncio.Task[None]] = []
        noisy = emulator.noisy
        mark = record.mark
        self.company_voice = Voice("gym", self.rng, noisy, deliver=self._to_sidecar, on_spoken=self._company_spoke, mark=mark)
        self.sam_voice = Voice("Sam", self.rng, noisy, deliver=self._to_sidecar, on_spoken=self._sam_spoke, on_start=self._sam_starts, mark=mark)
        self.sidecar_voice = Voice("Sidecar", self.rng, noisy, deliver=self._to_sam, on_start=self._sidecar_starts, mark=mark)

    async def run(self) -> None:
        import websockets

        try:
            await asyncio.sleep(1.5)
            twiml = await self.em.post(
                f"/twiml/task?userCallSid={urllib.parse.quote(self.record.user_sid)}",
                {"CallSid": self.outbound_sid},
            )
            relay = ET.fromstring(twiml).find(".//ConversationRelay")
            if relay is None:
                self.record.failures.append("task TwiML had no ConversationRelay")
                return
            params = {p.get("name"): p.get("value") for p in relay.findall("Parameter")}
            self.task_attrs = dict(relay.attrib)
            self.task_params = params
            self.task_ws = await self.em.connect(relay.get("url", ""))
            await self.task_ws.send(json.dumps(self._task_setup("initial")))
            self.readers.append(asyncio.create_task(self._read_task()))
            entry = "/pharmacy" if self.record.dialed == self.em.pharmacy_number else "/ivr"
            document = await self.em.post(entry, {"CallSid": self.gym_sid, "From": os.environ["TWILIO_FROM_NUMBER"]})
            self.ivr_task = asyncio.create_task(self._run_document(document))
            await self.ivr_task
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            if not self.ended:
                where = traceback.format_exc(limit=-4).strip().replace("\n", " | ")
                self.record.failures.append(f"company line error: {exc!r} at {where}")
        finally:
            await self.hangup("the gym's phone system finished")

    async def hangup(self, why: str) -> None:
        if self.ended:
            return
        self.ended = True
        self.record.company_ended_by = why
        await asyncio.sleep(0.2)
        for voice in (self.company_voice, self.sam_voice, self.sidecar_voice):
            voice.close()
        if self.ivr_task is not None and not self.ivr_task.done() and asyncio.current_task() is not self.ivr_task:
            self.ivr_task.cancel()
        for ws in (self.rep_ws, self.task_ws):
            if ws is not None:
                try:
                    await ws.close()
                except Exception:
                    pass
        for reader in self.readers:
            if reader is not asyncio.current_task():
                reader.cancel()
        try:
            await self.em.post("/call-status", {"CallSid": self.outbound_sid, "CallStatus": "completed"})
        except Exception:
            pass

    def _task_setup(self, connection_type: str) -> dict[str, Any]:
        setup: dict[str, Any] = {
            "type": "setup",
            "callSid": self.outbound_sid,
            "from": "+441353885285",
            "to": self.record.dialed,
            "connectionType": connection_type,
            "customParameters": self.task_params,
        }
        if connection_type == "reconnect":
            setup["reconnectAttempt"] = 1
        return setup

    async def _drop_task_socket(self) -> None:
        """Drop Sidecar's company-leg socket; Conversation Relay buffers events and reconnects."""
        import websockets

        await asyncio.sleep(self.rng.uniform(0.5, 2.0))
        if self.ended or self.task_ws is None:
            return
        self.task_down = True
        self.record.mark("emulator", "Sidecar's company-leg socket dropped")
        old = self.task_ws
        try:
            old.transport.abort()
        except Exception:
            await old.close(code=1011)
        await asyncio.sleep(self.rng.uniform(2.0, 5.0))
        if self.ended:
            return
        self.task_ws = await self.em.connect(self.task_attrs.get("url", ""))
        await self.task_ws.send(json.dumps(self._task_setup("reconnect")))
        self.record.mark("emulator", f"socket reconnected, replaying {len(self.task_buffer)} buffered events")
        buffered, self.task_buffer = self.task_buffer, []
        self.task_down = False
        self.record.reconnected = True
        for message in buffered:
            await self._send(self.task_ws, message)
        self.readers.append(asyncio.create_task(self._read_task()))

    # --- audio paths

    async def _to_sidecar(self, fragment: str, partial: bool) -> None:
        if self.ended or self.task_ws is None:
            return
        await self._relay_input(self.task_ws, self.task_attrs, self.sidecar_voice, "Sidecar", fragment, partial)

    async def _to_sam(self, fragment: str, partial: bool) -> None:
        if self.ended or self.rep_ws is None:
            return
        await self._relay_input(self.rep_ws, self.rep_attrs, self.sam_voice, "Sam", fragment, partial)

    async def _relay_input(self, ws: Any, attrs: dict[str, str], own_voice: Voice, listener: str, fragment: str, partial: bool) -> None:
        """Deliver speech the way Conversation Relay would, given that leg's TwiML attributes."""
        if own_voice.speaking and attrs.get("reportInputDuringAgentSpeech", "none") not in {"speech", "any"}:
            if not partial:
                self.record.dropped.append(f"{listener} never received {fragment!r} because its own voice was playing")
            return
        if partial and attrs.get("partialPrompts", "false") != "true":
            return
        message = {"type": "prompt", "voicePrompt": fragment, "lang": "en-US", "last": not partial}
        if ws is self.task_ws and self.task_down:
            if len(self.task_buffer) < 500:
                self.task_buffer.append(message)
            return
        await self._send(ws, message)

    async def _send(self, ws: Any, message: dict[str, Any]) -> None:
        try:
            await ws.send(json.dumps(message))
        except Exception:
            pass

    async def _company_spoke(self, text: str) -> None:
        self.record.company_said.append(text)
        if self.record.scenario.drop_task_socket and not self.dropped_once and "Please hold" in text:
            self.dropped_once = True
            self.readers.append(asyncio.create_task(self._drop_task_socket()))

    async def _sam_spoke(self, text: str) -> None:
        self.record.sam_said.append(text)

    async def _sidecar_starts(self, text: str) -> None:
        if self.sam_voice.speaking:
            self.record.overlaps.append(text)

    async def _sam_starts(self, text: str) -> None:
        if self.sidecar_voice.speaking:
            self.record.sam_overlaps.append(text)

    # --- Sidecar's task relay

    async def _read_task(self) -> None:
        ws = self.task_ws
        try:
            async for raw in ws:
                message = json.loads(raw)
                kind = message.get("type")
                if kind == "text":
                    token = str(message.get("token") or "")
                    self.record.sidecar_to_company.append(token)
                    trouble = self.record.scenario.relay_trouble
                    relays = [line for line in self.record.sidecar_to_company if "alex" in line.lower()]
                    if trouble and len(relays) == 2 and relays[-1] == token:
                        self.readers.append(asyncio.create_task(self._troubled_relay(token, trouble)))
                    else:
                        self.sidecar_voice.say(token)
                elif kind == "sendDigits":
                    for digit in str(message.get("digits") or ""):
                        self.record.mark("Sidecar presses", digit)
                        self.record.presses.append(digit)
                        self.dtmf.put_nowait(digit)
                elif kind == "end":
                    await self.sidecar_voice.wait_idle()
                    await self.hangup("Sidecar ended the company call")
                    return
        except Exception:
            pass
        if self.task_down or ws is not self.task_ws:
            return
        if not self.ended:
            await self.hangup("Sidecar's task socket closed")

    async def _troubled_relay(self, token: str, trouble: str) -> None:
        """A short apology reaches Sam first, and the corrected details follow much later."""
        self.record.mark("emulator", f"{trouble} relay")
        await self._to_sam("I apologize for the confusion.", False)
        if trouble == "long":
            await asyncio.sleep(0.6)
            for _ in range(16):
                await self._to_sam("The member's name", True)
                await asyncio.sleep(0.5)
        else:
            for _ in range(300):
                if sum(line.startswith("One moment please") for line in self.record.sidecar_to_company) >= 3:
                    break
                await asyncio.sleep(0.1)
        await self._to_sam(token, False)

    # --- the gym's TwiML

    async def _run_document(self, document: str) -> None:
        from app import pharmacy
        from app.company import INFO, INVALID_LINE, NO_INPUT_LINE, QUEUE_WRONG

        root = ET.fromstring(document)
        for verb in list(root):
            if self.ended:
                return
            tag = verb.tag
            if tag == "Say":
                await self.company_voice.say(verb.text or "")
            elif tag == "Pause":
                await asyncio.sleep(int(verb.get("length", "1")) * self.em.pause_scale)
            elif tag == "Gather":
                spoken = " ".join((say.text or "") for say in verb.findall("Say"))
                if INVALID_LINE in spoken or QUEUE_WRONG in spoken or any(
                    text in spoken for text in (*INFO.values(), *pharmacy.INFO.values())
                ):
                    self.record.wrong_presses += 1
                if NO_INPUT_LINE and NO_INPUT_LINE in spoken:
                    self.record.menu_repeats += 1
                while not self.dtmf.empty():
                    self.dtmf.get_nowait()
                speaking = self.company_voice.say(spoken)
                digit_wait = asyncio.create_task(self.dtmf.get())
                done, _ = await asyncio.wait({digit_wait, speaking}, return_when=asyncio.FIRST_COMPLETED)
                digit = ""
                if digit_wait in done:
                    digit = digit_wait.result()
                    self.company_voice.cut()
                else:
                    try:
                        digit = await asyncio.wait_for(digit_wait, timeout=float(verb.get("timeout", "5")))
                    except asyncio.TimeoutError:
                        digit = ""
                if not digit_wait.done():
                    digit_wait.cancel()
                limit = int(verb.get("numDigits", "1"))
                finish = verb.get("finishOnKey", "")
                while digit and len(digit) < limit and not self.dtmf.empty():
                    more = self.dtmf.get_nowait()
                    if more == finish:
                        break
                    digit += more
                if digit:
                    following = await self.em.post(verb.get("action", ""), {"CallSid": self.gym_sid, "Digits": digit})
                    await self._run_document(following)
                    return
            elif tag == "Redirect":
                following = await self.em.post((verb.text or "").strip(), {"CallSid": self.gym_sid})
                await self._run_document(following)
                return
            elif tag == "Hangup":
                await self.company_voice.wait_idle()
                return
            elif tag == "Connect":
                relay = verb.find("ConversationRelay")
                if relay is not None:
                    await self._run_sam(relay)

    async def _run_sam(self, relay: ET.Element) -> None:
        import websockets

        self.rep_attrs = dict(relay.attrib)
        self.rep_ws = await self.em.connect(relay.get("url", ""))
        await self.rep_ws.send(json.dumps({"type": "setup", "callSid": self.gym_sid, "from": "+441353885285"}))
        greeting = relay.get("welcomeGreeting") or ""
        if greeting:
            self.sam_voice.say(greeting)
        try:
            async for raw in self.rep_ws:
                message = json.loads(raw)
                if message.get("type") == "text":
                    self.sam_voice.say(str(message.get("token") or ""))
                elif message.get("type") == "end":
                    await self.sam_voice.wait_idle()
                    return
        except Exception:
            return


class Caller:
    """The person who called Sidecar, following a scenario."""

    def __init__(self, emulator: Emulator, record: CallRecord) -> None:
        self.em = emulator
        self.record = record
        self.scenario = record.scenario
        self.rng = random.Random(record.seed)
        self.ws: Any = None
        self.details = list(self.scenario.details)
        self.decisions = list(self.scenario.decisions)
        self.questions_seen = 0
        self.stayed_quiet = False
        self.hold_actions_done = False
        self.interrupted = False
        self.done = asyncio.Event()
        self.voice = Voice("Sidecar to caller", self.rng, False, on_spoken=self._heard, on_start=self._agent_starts, mark=record.mark)
        self.actions: asyncio.Queue[Callable[[], Awaitable[None]]] = asyncio.Queue()

    async def run(self, deadline: float) -> None:
        import websockets

        twiml = await self.em.post("/twiml", {"CallSid": self.record.user_sid, "From": self.record.caller_number})
        relay = ET.fromstring(twiml).find(".//ConversationRelay")
        assert relay is not None, "caller TwiML had no ConversationRelay"
        self.ws = await self.em.connect(relay.get("url", ""))
        await self.ws.send(
            json.dumps(
                {
                    "type": "setup",
                    "callSid": self.record.user_sid,
                    "from": self.record.caller_number,
                    "to": "+441353885285",
                    "customParameters": {},
                }
            )
        )
        reader = asyncio.create_task(self._read())
        worker = asyncio.create_task(self._act())
        self.voice.say(relay.get("welcomeGreeting") or "")
        try:
            await asyncio.wait_for(self.done.wait(), timeout=deadline)
        except asyncio.TimeoutError:
            self.record.failures.append(f"call did not finish within {deadline:.0f} seconds")
        finally:
            await self.hang_up(abrupt=self.scenario.hang_up_abruptly and self.scenario.hang_up_on_hold)
            reader.cancel()
            worker.cancel()
            self.voice.close()

    async def hang_up(self, *, abrupt: bool = False) -> None:
        if self.ws is None:
            return
        ws, self.ws = self.ws, None
        try:
            if abrupt:
                ws.transport.abort() if hasattr(ws, "transport") else await ws.close(code=1006)
            else:
                await ws.close()
        except Exception:
            pass
        self.done.set()

    async def say(self, text: str) -> None:
        """Speak one turn once Sidecar has finished talking, like a polite caller."""
        await self.voice.wait_idle()
        await asyncio.sleep(self.rng.uniform(0.6, 1.4))
        await self.voice.wait_idle()
        if self.ws is None:
            return
        self.record.caller_said.append(text)
        self.record.mark("caller says", text)
        await self._send({"type": "info", "name": "clientSpeaking", "value": "on"})
        await asyncio.sleep(speech_seconds(text))
        await self._send({"type": "info", "name": "clientSpeaking", "value": "off"})
        await self._send({"type": "prompt", "voicePrompt": text, "lang": "en-US", "last": True})

    async def say_in_breaths(self, parts: tuple[str, ...]) -> None:
        for index, part in enumerate(parts):
            if index == 0:
                await self.say(part)
            else:
                await asyncio.sleep(self.rng.uniform(0.5, 1.1))
                if self.ws is None:
                    return
                self.record.caller_said.append(part)
                self.record.mark("caller says", part)
                await self._send({"type": "info", "name": "clientSpeaking", "value": "on"})
                await asyncio.sleep(speech_seconds(part))
                await self._send({"type": "info", "name": "clientSpeaking", "value": "off"})
                await self._send({"type": "prompt", "voicePrompt": part, "lang": "en-US", "last": True})

    async def _send(self, message: dict[str, Any]) -> None:
        if self.ws is None:
            return
        try:
            await self.ws.send(json.dumps(message))
        except Exception:
            pass

    async def _agent_starts(self, text: str) -> None:
        await self._send({"type": "info", "name": "agentSpeaking", "value": "on"})
        if self.scenario.interrupt_offer and not self.interrupted and _is_offer_question(text):
            self.interrupted = True
            asyncio.create_task(self._interrupt(text))

    async def _interrupt(self, text: str) -> None:
        """Talk over Sidecar the way Conversation Relay reports a barge-in."""
        await asyncio.sleep(2.0)
        if self.ws is None or not self.voice.speaking:
            return
        self.voice.cut()
        self.record.interrupts += 1
        self.record.mark("caller interrupts", text)
        await self._send(
            {"type": "interrupt", "utteranceUntilInterrupt": " ".join(text.split()[:5]), "durationUntilInterruptMs": 2000}
        )
        await self._send({"type": "info", "name": "agentSpeaking", "value": "off"})
        self.queue(lambda: self.say("Sorry, what was that?"))

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                message = json.loads(raw)
                if message.get("type") == "text":
                    self.voice.say(str(message.get("token") or ""))
                elif message.get("type") == "end":
                    self.record.ended_by_sidecar = True
                    asked = bool(self.scenario.goodbye) and self.scenario.goodbye in self.record.caller_said
                    if asked and self.voice.busy:
                        self.record.failures.append("Sidecar ended the call before finishing its goodbye")
                    await self.voice.wait_idle()
                    if not asked:
                        self.record.failures.append("Sidecar ended the caller's call")
                    self.done.set()
                    return
        except Exception:
            return

    async def _act(self) -> None:
        while True:
            action = await self.actions.get()
            await action()

    def queue(self, action: Callable[[], Awaitable[None]]) -> None:
        self.actions.put_nowait(action)

    async def _heard(self, text: str) -> None:
        await self._send({"type": "info", "name": "agentSpeaking", "value": "off"})
        self.record.caller_heard.append(text)
        lowered = text.lower()
        scenario = self.scenario
        if text.startswith("Hi, this is Sidecar"):
            self.queue(lambda: self.say(scenario.opening))
            return
        hold_cue = "i typed your" if scenario.company == "pharmacy" else "on hold"
        if hold_cue in lowered and not self.hold_actions_done:
            self.hold_actions_done = True
            if scenario.stop_on_hold:
                name = scenario.company
                self.queue(lambda: self.say(self.rng.choice((f"Stop the {name} call.", f"Cancel the {name} call.", "Stop."))))
                return
            if scenario.hang_up_on_hold:
                self.queue(self._hang_up_now)
                return
            for line in scenario.on_hold:
                self.queue(lambda line=line: self.say(line))
            return
        if "the reference is" in lowered or "will not guess" in lowered:
            self.queue(self._say_goodbye if scenario.goodbye else self._finish_soon)
            return
        if text.startswith("I stopped the ") or "did not finish" in lowered or "took too long" in lowered:
            self.queue(self._finish_soon)
            return
        if "?" in text and not text.startswith("Are you still there"):
            self._answer(text)

    def _answer(self, question: str) -> None:
        lowered = question.lower()
        self.questions_seen += 1
        if self.scenario.silent_first_question and not self.stayed_quiet:
            self.stayed_quiet = True
            return
        if ("offer" in lowered or "half price" in lowered or "tomorrow" in lowered) and self.decisions:
            decision = self.decisions.pop(0) if len(self.decisions) > 1 else self.decisions[0]
            self.queue(lambda: self.say(decision))
            return
        if self.scenario.relay_trouble == "late" and self.questions_seen > 2 and re.search(r"name|birth", lowered):
            return
        if re.search(r"name|birth|details|find|prescription", lowered) and self.details:
            parts = self.details.pop(0) if len(self.details) > 1 else self.details[0]
            wants_name, wants_date = "name" in lowered, "birth" in lowered
            if wants_name != wants_date and len(parts) > 1:
                dated = re.compile(r"\d|" + "|".join(_MONTHS))
                parts = tuple(p for p in parts if bool(dated.search(p)) == wants_date) or parts
            self.queue(lambda: self.say_in_breaths(parts))
            return
        if "what should i tell them" in lowered or "do you want" in lowered:
            self.queue(lambda: self.say("I'm not sure."))

    async def _hang_up_now(self) -> None:
        await asyncio.sleep(self.rng.uniform(0.5, 2.0))
        await self.hang_up(abrupt=self.scenario.hang_up_abruptly)

    async def _say_goodbye(self) -> None:
        await asyncio.sleep(2.0)
        await self.say(self.scenario.goodbye)
        try:
            await asyncio.wait_for(self.done.wait(), timeout=15)
        except asyncio.TimeoutError:
            await self.hang_up()

    async def _finish_soon(self) -> None:
        await asyncio.sleep(5.0)
        await self.voice.wait_idle()
        await self.hang_up()


# ---------------------------------------------------------------- checks


_RESULT_WORDS = {
    "cancelled": "cancelled your membership",
    "kept_with_offer": "kept the membership",
    "refill_booked": "booked your refill",
}
_NOT_REQUESTED = re.compile(r"\b(membership number|account number|post ?code|password|card number)\b", re.I)


def _check(record: CallRecord, server: Any) -> None:
    scenario = record.scenario
    fail = record.failures.append
    results = [line for line in record.caller_heard if "the reference is" in line.lower() or "will not guess" in line.lower()]
    questions = [
        line for line in record.caller_heard
        if "?" in line and not line.startswith(("Hi, this is Sidecar", "Are you still there"))
    ]
    sam_lines = " ".join(record.sam_said)
    real_codes = re.findall(r"reference(?: for the offer)? is (\d(?:, \d){3})", sam_lines)
    real = real_codes[0].replace(", ", "") if real_codes else ""

    if scenario.expect in _RESULT_WORDS:
        if len(results) != 1:
            fail(f"caller heard {len(results)} result lines, wanted exactly 1")
        heard = ""
        if results:
            if _RESULT_WORDS[scenario.expect] not in results[0]:
                fail(f"result line does not say the expected outcome: {results[0]!r}")
            match = re.search(r"reference is (\d(?:, \d){3})", results[0])
            heard = match.group(1).replace(", ", "") if match else ""
        if not real:
            fail("Sam never issued a reference")
        elif heard != real:
            fail(f"caller heard reference {heard or 'none'}, Sam issued {real}")
        if scenario.expect == "cancelled" and "I have cancelled the membership" not in sam_lines:
            fail("the gym did not cancel")
        if scenario.expect == "kept_with_offer" and "I have applied the offer" not in sam_lines:
            fail("the gym did not apply the offer")
        if scenario.slot:
            if f"for collection {scenario.slot}." not in sam_lines:
                fail(f"the pharmacy did not book {scenario.slot}")
            if results and scenario.slot not in results[0]:
                fail(f"result line does not give the pickup time: {results[0]!r}")
            if record.receipts and scenario.slot not in record.receipts[0][1]:
                fail("text receipt does not give the pickup time")
        if scenario.us_caller:
            if record.receipts:
                fail("a text receipt was sent to a US number")
            if server.TASK_SMS_UNAVAILABLE not in record.caller_heard:
                fail("US caller was not told why there is no text receipt")
        else:
            if len(record.receipts) != 1:
                fail(f"{len(record.receipts)} text receipts, wanted exactly 1")
            elif real and real not in record.receipts[0][1]:
                fail("text receipt does not contain the reference")
            if not any(line.startswith("I have also sent you a text") for line in record.caller_heard):
                fail("caller was not told about the text receipt")
        if record.hangups:
            fail("Sidecar hung up a company call that finished normally")
    else:
        if results:
            fail(f"caller heard a result in a {scenario.expect} scenario")
        if record.receipts:
            fail("a text receipt was sent for a call that did not finish")
        if not record.hangups:
            fail("Sidecar did not hang up the company call")
        if scenario.expect == "stopped" and not any(
            line.startswith(f"I stopped the {scenario.company} call") for line in record.caller_heard
        ):
            fail(f"caller was not told the {scenario.company} call stopped")

    if record.dialed and record.dialed != server.settings.company_number(scenario.company):
        fail(f"Sidecar dialed {record.dialed} for a {scenario.company} task")
    if scenario.company == "pharmacy":
        for line in record.caller_heard:
            if not line.startswith(("Hi, this is Sidecar", "Are you still there")) and re.search(r"\bgym\b", line, re.I):
                fail(f"Sidecar mentioned the gym on a pharmacy call: {line!r}")

    if record.wrong_presses:
        fail(f"{record.wrong_presses} wrong key presses")
    if record.menu_repeats:
        fail(f"the gym repeated a menu {record.menu_repeats} times because Sidecar was too slow")
    if len(questions) > scenario.max_questions + (1 if scenario.silent_first_question else 0):
        fail(f"caller was asked {len(questions)} questions, at most {scenario.max_questions} expected")
    for line in questions:
        if _NOT_REQUESTED.search(line):
            fail(f"caller was asked for something the gym never requested: {line!r}")
    for line in record.sidecar_to_company:
        if re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", line):
            fail(f"Sidecar read a numeric date to the gym: {line!r}")
        if _NOT_REQUESTED.search(line):
            fail(f"Sidecar mentioned a detail nobody asked for: {line!r}")
    to_person = [line for line in record.sidecar_to_company if not line.startswith("One moment please")]
    if record.sam_said and to_person and not re.search(r"\bAI\b", to_person[0]):
        fail(f"Sidecar's first words to Sam did not say it is an AI: {to_person[0]!r}")
    confused = [line for line in record.sam_said if "did not quite get that" in line or line.startswith("Sorry, I need the member")]
    if scenario.relay_trouble == "late":
        if len(confused) != 1:
            fail(f"Sam was confused {len(confused)} times, wanted exactly 1")
        offers = [line for line in record.caller_heard if _is_offer_question(line)]
        if not offers or offers[0].startswith("Sorry, do you want"):
            fail("the caller was not told the full offer")
        asked_again = sum(bool(re.search(r"name|birth", line, re.I)) for line in questions) > 2
        if asked_again and not any(line.startswith("Never mind that") for line in offers):
            fail("Sidecar did not move on from the old question to the full offer")
    elif confused:
        fail(f"Sam could not follow Sidecar {len(confused)} times: {confused[0]!r}")
    if record.overlaps:
        fail(f"Sidecar talked over Sam {len(record.overlaps)} times: {record.overlaps[0]!r}")
    if record.sam_overlaps:
        fail(f"Sam talked over Sidecar {len(record.sam_overlaps)} times: {record.sam_overlaps[0]!r}")
    if record.dropped:
        fail(f"speech was lost {len(record.dropped)} times: {record.dropped[0]}")
    if scenario.silent_first_question and not any(line.startswith("Sorry, they are still waiting") for line in record.caller_heard):
        fail("Sidecar did not re-ask the unanswered question")
    if scenario.interrupt_offer and not record.interrupts:
        fail("the caller never got to interrupt the offer question")
    if scenario.interrupt_offer and not any(_is_offer_question(line) for line in record.caller_heard):
        fail("the caller interrupted the offer question and never heard it in full")
    if scenario.drop_task_socket and not record.reconnected:
        fail("the company-leg socket never dropped and reconnected")
    if scenario.goodbye:
        if not record.ended_by_sidecar:
            fail("the caller asked Sidecar to hang up and it stayed on the line")
        if not record.caller_heard or record.caller_heard[-1] != server.CALLER_GOODBYE:
            fail("the caller did not hear Sidecar's goodbye last")
    if record.session_left_open:
        fail("the server kept the call session after the caller hung up")


# ---------------------------------------------------------------- running


class _ErrorLog(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(self.format(record))


async def _check_security_is_on(em: Emulator, server: Any) -> list[str]:
    """Unsigned requests must be refused, or the signed runs prove nothing about the security path."""
    import websockets

    failures: list[str] = []
    if not server.signatures_enabled(server.settings):
        failures.append("the server started with signature checks off")
    for path in ("/twiml", "/twiml/task?userCallSid=CAnobody", "/call-status", "/pharmacy", "/pharmacy/entry"):
        try:
            await em.post(path, {"CallSid": "CAunsigned"}, signed=False)
            failures.append(f"unsigned POST {path} was accepted")
        except RuntimeError as exc:
            if "403" not in str(exc):
                failures.append(f"unsigned POST {path} failed without a 403: {exc}")
    try:
        ws = await websockets.connect(em.local(f"wss://{EMULATED_HOST}/ws"))
    except Exception:
        pass
    else:
        try:
            await asyncio.wait_for(ws.recv(), timeout=2)
            failures.append("unsigned WebSocket /ws stayed open")
        except websockets.ConnectionClosed:
            pass
        except asyncio.TimeoutError:
            failures.append("unsigned WebSocket /ws stayed open")
        finally:
            await ws.close()
    return failures


async def _run_call(em: Emulator, server: Any, scenario: Scenario, seed: int, deadline: float) -> CallRecord:
    user_sid = em.sid("user")
    prefix = "+1202555" if scenario.us_caller else "+44770090"
    record = CallRecord(scenario=scenario, seed=seed, user_sid=user_sid, caller_number=f"{prefix}{len(em.records_by_user):04d}")
    em.records_by_user[user_sid] = record
    caller = Caller(em, record)
    try:
        await caller.run(deadline)
    except Exception as exc:
        record.failures.append(f"caller error: {exc!r}")
    grace = 14.0 if scenario.hang_up_abruptly else 3.0
    await asyncio.sleep(grace)
    record.session_left_open = server.hub.get(user_sid) is not None
    call = em.calls_by_outbound.get(record.outbound_sid)
    if call is not None and not call.ended:
        record.failures.append("the company call was still connected after the caller hung up")
        await call.hangup("emulator cleanup")
    record.finished = time.monotonic()
    _check(record, server)
    return record


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def run_suite(args: argparse.Namespace) -> int:
    unknown = sorted(set(args.only) - {s.name for s in SCENARIOS})
    if unknown:
        print(f"Unknown scenarios: {', '.join(unknown)}", file=sys.stderr)
        return 2

    # Signatures stay on so every request takes the same security path as a real call.
    os.environ["TWILIO_VALIDATE_SIGNATURES"] = "true"
    os.environ["PUBLIC_HOST"] = EMULATED_HOST
    os.environ["AGENT_USE_GEMINI"] = "true" if args.llm else "false"
    os.environ["TWILIO_ACCOUNT_SID"] = "ACemulator"
    os.environ["TWILIO_AUTH_TOKEN"] = "emulator-auth-token"
    os.environ["TWILIO_FROM_NUMBER"] = "+441353885285"
    os.environ["SMS_FROM"] = "Sidecar"
    os.environ["SMS_RECEIPTS"] = "true"
    for limit_name in ("CALLER_TIME_LIMIT_SECONDS", "MAX_ACTIVE_CALLS", "MAX_DAILY_CALLS"):
        os.environ[limit_name] = "0"
    os.environ.setdefault("MOCK_IVR_NUMBER", "+441388435861")
    os.environ["MOCK_PHARMACY_NUMBER"] = "+441637801835"

    import uvicorn

    import app.calls as calls_module
    import app.main as server
    import app.sms as sms_module

    errors = _ErrorLog()
    errors.setFormatter(logging.Formatter("%(name)s %(message)s"))
    logging.getLogger().addHandler(errors)
    if not args.verbose:
        logging.getLogger().setLevel(logging.WARNING)
        for name in ("sidecar", "sidecar.agent", "sidecar.calls", "sidecar.agent_llm", "uvicorn.error"):
            logging.getLogger(name).setLevel(logging.WARNING)

    port = _free_port()
    em = Emulator(
        port,
        noisy=args.noise,
        pause_scale=args.pause_scale,
        account_sid=server.settings.twilio_account_sid,
        auth_token=server.settings.twilio_auth_token,
    )
    calls_module.Client = NoTwilio
    sms_module.Client = NoTwilio
    from app.call_log import ROOT, CallLogBook

    server.call_logs = CallLogBook(ROOT / "logs" / "emulator")
    server.place_gym_call = em.place_call
    server.hangup_call = em.hang_up
    server.send_receipt = em.send_receipt
    if not args.real_chat:
        server.sessions = FakeChat()  # type: ignore[assignment]
    if args.brain_delay:
        from app.agent import TaskAgent

        low, high = args.brain_delay
        decide = TaskAgent._decide

        def slow_decide(agent: TaskAgent, trigger: str) -> Any:
            time.sleep(random.uniform(low, high))
            return decide(agent, trigger)

        TaskAgent._decide = slow_decide  # type: ignore[method-assign]

    loop_errors: list[str] = []
    asyncio.get_running_loop().set_exception_handler(lambda _loop, ctx: loop_errors.append(str(ctx.get("exception") or ctx.get("message"))))

    config = uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning", ws="websockets", lifespan="off")
    uv = uvicorn.Server(config)
    serving = asyncio.create_task(uv.serve())
    while not uv.started:
        await asyncio.sleep(0.05)

    security_failures = await _check_security_is_on(em, server)

    chosen = [s for s in SCENARIOS if not args.only or s.name in args.only]
    jobs = [(scenario, args.seed + round_index * 100 + index) for round_index in range(args.runs) for index, scenario in enumerate(chosen)]
    limit = asyncio.Semaphore(args.parallel)

    async def guarded(scenario: Scenario, seed: int) -> CallRecord:
        async with limit:
            return await _run_call(em, server, scenario, seed, args.deadline)

    records = await asyncio.gather(*(guarded(s, seed) for s, seed in jobs))

    uv.should_exit = True
    await serving

    passed = sum(1 for r in records if not r.failures)
    slow = f", {args.brain_delay[0]:g}-{args.brain_delay[1]:g}s extra per decision" if args.brain_delay else ""
    print(f"\nPassed {passed} of {len(records)} emulated calls ({'noisy' if args.noise else 'clean'} line, "
          f"{'Gemini' if args.llm else 'rules'} brain{slow}, {args.parallel} at a time).")
    print("| Scenario | Seed | Result | Seconds | Questions | Presses | Overlaps |")
    print("|---|---|---|---|---|---|---|")
    for r in records:
        questions = sum(1 for line in r.caller_heard if "?" in line and not line.startswith(("Hi, this is Sidecar", "Are you still")))
        result = "pass" if not r.failures else "FAIL"
        print(f"| {r.scenario.name} | {r.seed} | {result} | {r.finished - r.started:.0f} | {questions} | {''.join(r.presses)} | {len(r.overlaps)} |")
    for r in records:
        if r.failures:
            print(f"\n## FAIL {r.scenario.name} (seed {r.seed})")
            for failure in r.failures:
                print(f"- {failure}")
            if args.verbose or args.show_failures:
                _print_transcript(r)
            if args.timeline:
                _print_timeline(r)
    if em.transport_retries:
        print(f"\n## HTTP connection resets ({len(em.transport_retries)}), retried once; counts as a failure")
        for line in em.transport_retries:
            print(f"- {line}")
    if em.unmatched_receipts:
        print(f"\n## Text receipts sent to unknown numbers ({len(em.unmatched_receipts)})")
        for to, body in em.unmatched_receipts:
            print(f"- {to}: {body[:120]}")
    if errors.records or loop_errors:
        print("\n## Server errors")
        for line in errors.records + loop_errors:
            print(f"- {line[:300]}")
    if security_failures:
        print("\n## Signature checks were not enforced, so this run does not match a real call")
        for line in security_failures:
            print(f"- {line}")
    clean = (
        passed == len(records)
        and not security_failures
        and not errors.records
        and not loop_errors
        and not em.unmatched_receipts
        and not em.transport_retries
    )
    return 0 if clean else 1


def _print_transcript(record: CallRecord) -> None:
    print("  Caller heard:")
    for line in record.caller_heard:
        print(f"    > {line}")
    print("  Caller said: " + " | ".join(record.caller_said))
    print("  Sidecar to company:")
    for line in record.sidecar_to_company:
        print(f"    > {line}")
    print("  Sam said:")
    for line in record.sam_said:
        print(f"    > {line}")
    print(f"  Presses: {''.join(record.presses)}; company ended by: {record.company_ended_by}")


def _print_timeline(record: CallRecord) -> None:
    print("  Timeline:")
    for at, who, text in record.timeline:
        print(f"    {at:7.2f}  {who}: {text}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sidecar end to end against emulated phone lines.")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--noise", action="store_true", help="rougher speech-to-text and more fragmenting")
    parser.add_argument("--llm", action="store_true", help="use the Gemini brain on the company call")
    parser.add_argument("--real-chat", action="store_true", help="use Gemini for the caller's free conversation")
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--pause-scale", type=float, default=1.0, help="scale the gym's <Pause> lengths")
    parser.add_argument("--deadline", type=float, default=300.0)
    parser.add_argument(
        "--brain-delay",
        type=lambda v: tuple(float(x) for x in v.split(",")),
        default=None,
        help="MIN,MAX seconds added to every company-call decision, like a slow model",
    )
    parser.add_argument("--only", type=lambda v: [s.strip() for s in v.split(",") if s.strip()], default=[])
    parser.add_argument("--show-failures", action="store_true")
    parser.add_argument("--timeline", action="store_true", help="print a timed event log for failed calls")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(run_suite(args)))


if __name__ == "__main__":
    main()
