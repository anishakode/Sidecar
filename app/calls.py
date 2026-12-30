"""Outbound company-call control and the bridge between the two calls."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.agent import TaskAgent
from app.config import Settings
from app.prompts import for_company

logger = logging.getLogger("sidecar.calls")

ACTIVE_STAGES = {"starting", "dialing", "calling", "menu", "holding", "talking", "asking"}
OUTBOUND_TIME_LIMIT_SECONDS = 360


@dataclass(frozen=True)
class Update:
    """Something Sidecar should say on the caller's line."""

    text: str
    kind: str = "progress"


@dataclass
class TaskSession:
    user_call_sid: str
    stage: str = "starting"
    spoken: str = "I am starting the gym call."
    outbound_sid: str | None = None
    agent: TaskAgent = field(default_factory=TaskAgent)
    updates: asyncio.Queue[Update] = field(default_factory=asyncio.Queue)
    answers: asyncio.Queue[str] = field(default_factory=asyncio.Queue)
    pending_question: str = ""
    finished: bool = False
    attempt: int = 1
    result_announced: bool = False
    cancellation_complete: bool = False
    result_line: str = ""
    caller_number: str = ""
    spoken_replacements: int = 0
    answered_for: int = 0

    @property
    def active(self) -> bool:
        return self.stage in ACTIVE_STAGES and not self.finished


class CallHub:
    """In-memory map of user calls to company task sessions."""

    def __init__(self) -> None:
        self._by_user: dict[str, TaskSession] = {}
        self._user_by_outbound: dict[str, str] = {}

    def get(self, user_call_sid: str | None) -> TaskSession | None:
        if not user_call_sid:
            return None
        return self._by_user.get(user_call_sid)

    def expecting(self, goal_id: str) -> bool:
        """Whether Sidecar is in the middle of calling this company."""
        return any(session.active and session.agent.goal.id == goal_id for session in self._by_user.values())

    def get_by_outbound(self, outbound_sid: str | None) -> TaskSession | None:
        if not outbound_sid:
            return None
        user_sid = self._user_by_outbound.get(outbound_sid)
        return self.get(user_sid)

    def start(self, user_call_sid: str, agent: TaskAgent | None = None) -> TaskSession:
        existing = self._by_user.get(user_call_sid)
        if existing and existing.active:
            return existing
        session = TaskSession(user_call_sid=user_call_sid)
        if agent is not None:
            session.agent = agent
            session.spoken = f"I am starting the {agent.goal.short} call."
        if existing:
            session.attempt = existing.attempt + 1
            if existing.agent.goal.id == session.agent.goal.id:
                session.cancellation_complete = existing.cancellation_complete
                session.result_line = existing.result_line
            session.caller_number = existing.caller_number
        self._by_user[user_call_sid] = session
        return session

    def bind_outbound(self, user_call_sid: str, outbound_sid: str) -> None:
        session = self._by_user.get(user_call_sid)
        if session is None:
            return
        session.outbound_sid = outbound_sid
        self._user_by_outbound[outbound_sid] = user_call_sid

    def note(self, session: TaskSession, stage: str, spoken: str, kind: str = "progress") -> None:
        goal = session.agent.goal
        spoken = for_company(spoken, goal.company, goal.short)
        session.stage = stage
        session.spoken = spoken
        if stage in {"done", "failed", "stopped"}:
            session.finished = True
            session.pending_question = ""
        if stage == "done":
            session.cancellation_complete = True
        if kind == "result" and session.result_announced:
            logger.info("skipped duplicate result user_call_sid=%s", session.user_call_sid)
            return
        self.tell(session, spoken, kind)

    def tell(self, session: TaskSession, text: str, kind: str = "progress") -> None:
        session.updates.put_nowait(Update(text=text, kind=kind))
        logger.info(
            "task update user_call_sid=%s stage=%s kind=%s text=%r",
            session.user_call_sid,
            session.stage,
            kind,
            text,
        )

    def ask(self, session: TaskSession, question: str) -> None:
        session.pending_question = question
        self.note(session, "asking", question, kind="question")

    def answer(self, session: TaskSession, text: str) -> None:
        session.answered_for = session.agent.replaced_questions
        session.pending_question = ""
        session.stage = "talking"
        session.spoken = f"I passed your answer on, and I am still talking to the {session.agent.goal.short}."
        session.answers.put_nowait(text)
        logger.info("caller answer relayed user_call_sid=%s", session.user_call_sid)

    def drop(self, user_call_sid: str | None) -> TaskSession | None:
        if not user_call_sid:
            return None
        session = self._by_user.pop(user_call_sid, None)
        if session and session.outbound_sid:
            self._user_by_outbound.pop(session.outbound_sid, None)
        return session


def place_gym_call(settings: Settings, user_call_sid: str, to: str = "") -> str:
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    call = client.calls.create(
        to=to or settings.mock_ivr_number,
        from_=settings.twilio_from_number,
        url=settings.task_twiml_url(user_call_sid),
        method="POST",
        status_callback=settings.call_status_url,
        status_callback_event=["initiated", "ringing", "answered", "completed"],
        status_callback_method="POST",
        time_limit=OUTBOUND_TIME_LIMIT_SECONDS,
    )
    logger.info(
        "placed company call user_call_sid=%s outbound_sid=%s",
        user_call_sid,
        call.sid,
    )
    return str(call.sid)


def hangup_call(settings: Settings, outbound_sid: str | None) -> None:
    if not outbound_sid:
        return
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    try:
        client.calls(outbound_sid).update(status="completed")
        logger.info("hung up outbound gym call outbound_sid=%s", outbound_sid)
    except TwilioRestException:
        logger.exception("could not hang up outbound gym call outbound_sid=%s", outbound_sid)
