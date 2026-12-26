"""Outbound gym-call control for the Sidecar companion demo."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.config import Settings
from app.navigator import GymNavigator

logger = logging.getLogger("sidecar.calls")

ACTIVE_STAGES = {"starting", "dialing", "calling", "menu", "holding"}


@dataclass
class TaskSession:
    user_call_sid: str
    stage: str = "starting"
    spoken: str = "I am starting the gym call."
    outbound_sid: str | None = None
    navigator: GymNavigator = field(default_factory=GymNavigator)
    updates: asyncio.Queue[str] = field(default_factory=asyncio.Queue)
    finished: bool = False
    attempt: int = 1
    result_announced: bool = False
    cancellation_complete: bool = False

    @property
    def active(self) -> bool:
        return self.stage in ACTIVE_STAGES and not self.finished


class CallHub:
    """In-memory map of user calls to gym task sessions."""

    def __init__(self) -> None:
        self._by_user: dict[str, TaskSession] = {}
        self._user_by_outbound: dict[str, str] = {}

    def get(self, user_call_sid: str | None) -> TaskSession | None:
        if not user_call_sid:
            return None
        return self._by_user.get(user_call_sid)

    def get_by_outbound(self, outbound_sid: str | None) -> TaskSession | None:
        if not outbound_sid:
            return None
        user_sid = self._user_by_outbound.get(outbound_sid)
        return self.get(user_sid)

    def start(self, user_call_sid: str) -> TaskSession:
        existing = self._by_user.get(user_call_sid)
        if existing and existing.active:
            return existing
        next_attempt = 1
        cancellation_complete = False
        if existing:
            next_attempt = existing.attempt + 1
            cancellation_complete = existing.cancellation_complete
        session = TaskSession(
            user_call_sid=user_call_sid,
            attempt=next_attempt,
            cancellation_complete=cancellation_complete,
        )
        self._by_user[user_call_sid] = session
        return session

    def bind_outbound(self, user_call_sid: str, outbound_sid: str) -> None:
        session = self._by_user.get(user_call_sid)
        if session is None:
            return
        session.outbound_sid = outbound_sid
        self._user_by_outbound[outbound_sid] = user_call_sid

    def note(self, session: TaskSession, stage: str, spoken: str) -> None:
        session.stage = stage
        session.spoken = spoken
        if stage in {"done", "failed", "stopped"}:
            session.finished = True
        if stage == "done":
            session.cancellation_complete = True
        if stage == "done" and session.result_announced:
            logger.info(
                "skipped duplicate done update user_call_sid=%s",
                session.user_call_sid,
            )
            return
        session.updates.put_nowait(spoken)
        logger.info(
            "task update user_call_sid=%s stage=%s text=%r",
            session.user_call_sid,
            stage,
            spoken,
        )

    def drop(self, user_call_sid: str | None) -> TaskSession | None:
        if not user_call_sid:
            return None
        session = self._by_user.pop(user_call_sid, None)
        if session and session.outbound_sid:
            self._user_by_outbound.pop(session.outbound_sid, None)
        return session


def place_gym_call(settings: Settings, user_call_sid: str) -> str:
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    call = client.calls.create(
        to=settings.mock_ivr_number,
        from_=settings.twilio_from_number,
        url=settings.task_twiml_url(user_call_sid),
        method="POST",
        status_callback=settings.call_status_url,
        status_callback_event=["initiated", "ringing", "answered", "completed"],
        status_callback_method="POST",
    )
    logger.info(
        "placed gym call user_call_sid=%s outbound_sid=%s",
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
