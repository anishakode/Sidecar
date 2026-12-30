"""Spending limits for a hosted Sidecar: call length, calls at once, and calls per day."""

from __future__ import annotations

import asyncio
import logging
import time
import xml.sax.saxutils as xml_escape
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from app.config import Settings
from app.prompts import CALL_TIME_UP, CALLS_BUSY, CALLS_DAILY_LIMIT, CALLS_UNAVAILABLE

logger = logging.getLogger("sidecar.limits")

DAY_SECONDS = 24 * 60 * 60
CONNECT_GRACE_SECONDS = 30
BACKSTOP_SECONDS = 30
BACKSTOP_DELAY_SECONDS = 3
# Turned-away calls only hear a short message, so they do not use up the daily limit.
SHORTEST_COUNTED_SECONDS = 20
API_TIMEOUT_SECONDS = 4


def _client(settings: Settings) -> Client:
    return Client(
        settings.twilio_account_sid,
        settings.twilio_auth_token,
        http_client=TwilioHttpClient(timeout=API_TIMEOUT_SECONDS),
    )


def recent_calls(settings: Settings) -> set[str]:
    """Calls to Sidecar's number in the last 24 hours, from Twilio's own history."""
    since = datetime.now(timezone.utc) - timedelta(seconds=DAY_SECONDS)
    calls = _client(settings).calls.list(to=settings.twilio_from_number, start_time_after=since, limit=500)
    counted: set[str] = set()
    for call in calls:
        if call.direction != "inbound":
            continue
        status = str(call.status or "")
        duration = int(call.duration or 0)
        if status in {"ringing", "in-progress", "queued"} or duration >= SHORTEST_COUNTED_SECONDS:
            counted.add(str(call.sid))
    return counted


def cap_call(settings: Settings, call_sid: str, seconds: int) -> None:
    """Ask Twilio to end the call itself, in case this server stops first."""
    try:
        _client(settings).calls(call_sid).update(time_limit=seconds)
    except Exception as exc:
        logger.warning("could not set the Twilio time limit call_sid=%s error=%s", call_sid, exc)


def end_call_with(settings: Settings, call_sid: str, message: str) -> None:
    twiml = f"<Response><Say>{xml_escape.escape(message)}</Say><Hangup/></Response>"
    call = _client(settings).calls(call_sid)
    try:
        call.update(twiml=twiml)
    except Exception as exc:
        logger.warning("could not say goodbye at the time limit call_sid=%s error=%s", call_sid, exc)
        try:
            call.update(status="completed")
        except Exception as again:
            logger.warning("could not end the call at the time limit call_sid=%s error=%s", call_sid, again)


@dataclass
class _Admitted:
    at: float
    connected: bool = False
    timer: asyncio.Task[None] | None = None


class CallLimits:
    def __init__(self) -> None:
        self.active: dict[str, _Admitted] = {}
        self.admitted: dict[str, float] = {}
        self.refused: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def admit(self, settings: Settings, call_sid: str) -> str:
        """Let a new caller in. Returns "" when allowed, or what to tell the caller."""
        if not settings.call_limits_on:
            return ""
        if not call_sid:
            return CALLS_UNAVAILABLE
        async with self._lock:
            if call_sid in self.active:
                return ""
            now = time.monotonic()
            self._tidy(settings, now)
            if settings.max_active_calls and len(self.active) >= settings.max_active_calls:
                return self._refuse(call_sid, now, CALLS_BUSY, "too many calls at once")
            if settings.max_daily_calls:
                try:
                    history = await asyncio.to_thread(recent_calls, settings)
                except Exception as exc:
                    logger.warning("could not read call history error=%s", exc)
                    return self._refuse(call_sid, now, CALLS_UNAVAILABLE, "call history unavailable")
                counted = (history | set(self.admitted)) - set(self.refused) - {call_sid}
                if len(counted) >= settings.max_daily_calls:
                    return self._refuse(call_sid, now, CALLS_DAILY_LIMIT, "daily limit reached")
            entry = _Admitted(at=now)
            self.active[call_sid] = entry
            self.admitted[call_sid] = now
            if settings.caller_time_limit:
                entry.timer = asyncio.create_task(self._watch(settings, call_sid))
            return ""

    def _refuse(self, call_sid: str, now: float, message: str, why: str) -> str:
        self.refused[call_sid] = now
        logger.warning("turned away a caller call_sid=%s reason=%s", call_sid, why)
        return message

    def _tidy(self, settings: Settings, now: float) -> None:
        longest = (settings.caller_time_limit or 4 * 60 * 60) + BACKSTOP_SECONDS + CONNECT_GRACE_SECONDS
        for sid, entry in list(self.active.items()):
            age = now - entry.at
            if age > longest or (not entry.connected and age > CONNECT_GRACE_SECONDS):
                self.release(sid)
        for book in (self.admitted, self.refused):
            for sid, at in list(book.items()):
                if now - at > DAY_SECONDS:
                    book.pop(sid, None)

    def connected(self, call_sid: str) -> None:
        entry = self.active.get(call_sid)
        if entry is not None:
            entry.connected = True

    def release(self, call_sid: str | None) -> None:
        entry = self.active.pop(call_sid or "", None)
        if entry is not None and entry.timer is not None:
            entry.timer.cancel()

    async def _watch(self, settings: Settings, call_sid: str) -> None:
        limit = settings.caller_time_limit
        delay = min(BACKSTOP_DELAY_SECONDS, limit)
        await asyncio.sleep(delay)
        await asyncio.to_thread(cap_call, settings, call_sid, limit + BACKSTOP_SECONDS)
        await asyncio.sleep(max(0, limit - delay))
        logger.warning("caller reached the time limit call_sid=%s", call_sid)
        await asyncio.to_thread(end_call_with, settings, call_sid, CALL_TIME_UP)
        self.active.pop(call_sid, None)
