"""Sidecar Phase 2 — companion Conversation Relay call plus mock gym task."""

from __future__ import annotations

import asyncio
import json
import logging
import xml.sax.saxutils as xml_escape
from typing import Any
import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, Response

from app.call_log import call_logs
from app.calls import CallHub, hangup_call, place_gym_call
from app.config import load_settings
from app.intent import (
    wants_gym_cancel,
    wants_recheck,
    wants_status,
    wants_stop_task,
)
from app.ivr import menu_twiml, welcome_twiml
from app.llm import GeminiSessions
from app.prompts import (
    TASK_ALREADY_DONE,
    TASK_ALREADY_FAILED,
    TASK_ALREADY_RUNNING,
    TASK_ALREADY_STOPPED,
    TASK_CALLING_SPOKEN,
    TASK_DIAL_FAILED,
    TASK_DONE_SPOKEN,
    TASK_DONE_WITHOUT_HEARD_CODE,
    TASK_FAILED_SPOKEN,
    TASK_HOLD_SPOKEN,
    TASK_MENU_SPOKEN,
    TASK_NOT_CONFIGURED,
    TASK_START_SPOKEN,
    TASK_STILL_RUNNING,
    TASK_STOPPED,
    WELCOME_GREETING,
)
from app.speech import claims_live_task_stopped

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sidecar")

settings = load_settings()
app = FastAPI(title="Sidecar", version="0.2.0")
sessions: GeminiSessions | None = None
hub = CallHub()

TASK_CONNECT_TIMEOUT_SECONDS = 25
TASK_TOTAL_TIMEOUT_SECONDS = 70


def get_sessions() -> GeminiSessions:
    global sessions
    if sessions is None:
        settings.require_runtime()
        sessions = GeminiSessions(
            settings.google_api_key,
            settings.gemini_model,
            settings.gemini_fallback_model,
        )
    return sessions


def _twiml(body: str, status_code: int = 200) -> Response:
    return Response(content=body, media_type="application/xml", status_code=status_code)


def _say_hangup(message: str, status_code: int = 200) -> Response:
    spoken = xml_escape.escape(message)
    return _twiml(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say>{spoken}</Say>
  <Hangup/>
</Response>
""",
        status_code=status_code,
    )


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "sidecar",
        "phase": 2,
        "public_host_configured": bool(settings.public_host),
        "gemini_configured": bool(settings.google_api_key),
        "task_calling_configured": settings.task_calling_configured,
        "model": settings.gemini_model,
        "fallback_model": settings.gemini_fallback_model,
    }


@app.api_route("/twiml", methods=["GET", "POST"])
async def twiml_endpoint() -> Response:
    """Return TwiML that connects the caller to Conversation Relay."""
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("twiml blocked: %s", exc)
        return _say_hangup(
            "Sidecar is not configured yet. Please check the environment settings and try again.",
            status_code=503,
        )

    greeting = xml_escape.escape(WELCOME_GREETING, {"'": "&apos;", '"': "&quot;"})
    provider = xml_escape.escape(settings.tts_provider)
    voice = xml_escape.escape(settings.tts_voice)
    ws_url = xml_escape.escape(settings.ws_url)

    return _twiml(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{ws_url}" welcomeGreeting="{greeting}" ttsProvider="{provider}" voice="{voice}" />
  </Connect>
</Response>
"""
    )


@app.api_route("/twiml/task", methods=["GET", "POST"])
async def twiml_task(request: Request) -> Response:
    """Connect the outbound gym call to a listen-and-press Conversation Relay."""
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("task twiml blocked: %s", exc)
        return _say_hangup(
            "Sidecar is not configured yet.",
            status_code=503,
        )

    user_call_sid = (request.query_params.get("userCallSid") or "").strip()
    if not user_call_sid:
        logger.warning("task twiml missing userCallSid")
        return _say_hangup("Sidecar could not match this gym call.")

    ws_url = xml_escape.escape(settings.task_ws_url)
    provider = xml_escape.escape(settings.tts_provider)
    voice = xml_escape.escape(settings.tts_voice)
    sid_attr = xml_escape.escape(user_call_sid, {"'": "&apos;", '"': "&quot;"})
    hints = xml_escape.escape(
        "Northline Gym,press 1,press one,membership,billing,hold,cancelled,confirmation code"
    )
    return _twiml(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{ws_url}" ttsProvider="{provider}" voice="{voice}" hints="{hints}">
      <Parameter name="userCallSid" value="{sid_attr}" />
    </ConversationRelay>
  </Connect>
</Response>
"""
    )


@app.api_route("/ivr", methods=["GET", "POST"])
async def ivr_welcome() -> Response:
    """Mock gym welcome menu. The gym number should webhook here."""
    action = f"{settings.https_base}/ivr/menu" if settings.public_host else "/ivr/menu"
    home = f"{settings.https_base}/ivr" if settings.public_host else "/ivr"
    return _twiml(welcome_twiml(action, home))


@app.api_route("/ivr/menu", methods=["GET", "POST"])
async def ivr_menu(request: Request) -> Response:
    digits = request.query_params.get("Digits") or ""
    if request.method == "POST":
        form = await request.form()
        digits = str(form.get("Digits") or digits)
    logger.info("gym menu digits=%r", digits)
    home = f"{settings.https_base}/ivr" if settings.public_host else "/ivr"
    return _twiml(menu_twiml(digits, home))


@app.post("/call-status")
async def call_status(request: Request) -> PlainTextResponse:
    form = await request.form()
    outbound_sid = str(form.get("CallSid") or "")
    status = str(form.get("CallStatus") or "").lower()
    session = hub.get_by_outbound(outbound_sid)
    logger.info(
        "gym call status outbound_sid=%s status=%s matched=%s",
        outbound_sid,
        status,
        bool(session),
    )
    if session and status in {"busy", "failed", "no-answer", "canceled"}:
        if session.active:
            hub.note(session, "failed", TASK_FAILED_SPOKEN)
            log = call_logs.get(session.user_call_sid)
            if log is not None:
                log.gym_failed = True
    return PlainTextResponse("ok")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Caller Conversation Relay: prompts in, spoken replies and task updates out."""
    await websocket.accept()
    call_sid: str | None = None
    llm = get_sessions()
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    inflight: asyncio.Task[tuple[int, str]] | None = None
    generation = 0
    pending_prompt = ""
    interrupted_before_reply = False
    update_waiter: asyncio.Task[str] | None = None

    async def reader() -> None:
        try:
            while True:
                await incoming.put(await websocket.receive_text())
        except WebSocketDisconnect:
            await incoming.put(None)
        except Exception:
            logger.exception("websocket reader failed call_sid=%s", call_sid)
            await incoming.put(None)

    reader_task = asyncio.create_task(reader())

    async def speak(text: str) -> None:
        await websocket.send_text(
            json.dumps({"type": "text", "token": text, "last": True})
        )
        logger.info("reply call_sid=%s text=%r", call_sid, text)
        log = call_logs.get(call_sid)
        if log is not None:
            log.sidecar(text)

    async def speak_canned(text: str) -> None:
        await speak(text)
        llm.remember_spoken(call_sid, text)

    async def start_reply(prompt: str) -> asyncio.Task[tuple[int, str]]:
        nonlocal generation
        generation += 1
        gen_id = generation
        if not call_sid:
            raise RuntimeError("reply started before setup")
        task = hub.get(call_sid)
        context = ""
        if task:
            context = f"stage={task.stage}; {task.spoken}"
        return asyncio.create_task(
            _reply_in_thread(llm, call_sid, prompt, gen_id, context)
        )

    async def handle_prompt(prompt: str) -> None:
        nonlocal inflight
        if not call_sid:
            return
        task = hub.get(call_sid)
        log = call_logs.get(call_sid)
        if log is not None and prompt:
            log.you(prompt)
            if wants_gym_cancel(prompt):
                log.heard_cancel = True
            if wants_status(prompt):
                log.heard_status = True
            if wants_stop_task(prompt):
                log.heard_stop = True
            if wants_recheck(prompt):
                log.heard_recheck = True
        if task and wants_stop_task(prompt):
            if task.active:
                task.stage = "stopped"
                task.spoken = TASK_STOPPED
                task.finished = True
                await asyncio.to_thread(hangup_call, settings, task.outbound_sid)
                if log is not None:
                    log.gym_stopped = True
                    log.action("Hung up the gym call.")
                await speak_canned(TASK_STOPPED)
                return
            if task.stage == "done" or task.cancellation_complete:
                await speak_canned(TASK_ALREADY_DONE)
                return
            if task.stage == "stopped":
                await speak_canned(TASK_ALREADY_STOPPED)
                return
            if task.stage == "failed":
                await speak_canned(TASK_ALREADY_FAILED)
                return
        if task and wants_status(prompt):
            await speak_canned(task.spoken)
            return
        if wants_gym_cancel(prompt) or (task and task.cancellation_complete and wants_recheck(prompt)):
            if task and task.active:
                await speak_canned(TASK_ALREADY_RUNNING)
                return
            if (
                task
                and task.cancellation_complete
                and not wants_recheck(prompt)
            ):
                await speak_canned(TASK_ALREADY_DONE)
                return
            if not settings.task_calling_configured:
                await speak_canned(TASK_NOT_CONFIGURED)
                return
            session = hub.start(call_sid)
            session.stage = "dialing"
            session.spoken = TASK_CALLING_SPOKEN
            await speak_canned(TASK_START_SPOKEN)
            try:
                outbound_sid = await asyncio.to_thread(
                    place_gym_call, settings, call_sid
                )
            except Exception:
                logger.exception("gym dial failed call_sid=%s", call_sid)
                session.stage = "failed"
                session.spoken = TASK_DIAL_FAILED
                session.finished = True
                await speak_canned(TASK_DIAL_FAILED)
                return
            hub.bind_outbound(call_sid, outbound_sid)
            if log is not None:
                log.mark_gym_call()
            asyncio.create_task(
                _watch_task_timeouts(call_sid, outbound_sid, session.attempt)
            )
            return
        inflight = await start_reply(prompt)

    try:
        while True:
            if inflight is None and not pending_prompt:
                waiters: set[asyncio.Task[Any]] = {asyncio.create_task(incoming.get())}
                getter = next(iter(waiters))
                session = hub.get(call_sid)
                if session is not None and update_waiter is None:
                    update_waiter = asyncio.create_task(session.updates.get())
                    waiters.add(update_waiter)

                done, _unfinished = await asyncio.wait(
                    waiters,
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if getter in done:
                    if update_waiter is not None and update_waiter not in done:
                        update_waiter.cancel()
                        try:
                            await update_waiter
                        except asyncio.CancelledError:
                            pass
                        update_waiter = None
                    elif update_waiter in done:
                        # Keep a task update that arrived with the caller message.
                        spoken_update = update_waiter.result()
                        update_waiter = None
                        session = hub.get(call_sid)
                        if session is not None:
                            session.updates.put_nowait(spoken_update)

                    raw = getter.result()
                    if raw is None:
                        break
                    handled = _handle_message(
                        raw,
                        call_sid=call_sid,
                        llm=llm,
                        pending_prompt=pending_prompt,
                        inflight=inflight,
                        interrupted_before_reply=interrupted_before_reply,
                    )
                    call_sid = handled.call_sid
                    pending_prompt = handled.pending_prompt
                    interrupted_before_reply = handled.interrupted_before_reply
                    if handled.prompt_to_start:
                        await handle_prompt(handled.prompt_to_start)
                    continue

                if update_waiter in done:
                    spoken_update = update_waiter.result()
                    update_waiter = None
                    getter.cancel()
                    try:
                        await getter
                    except asyncio.CancelledError:
                        pass
                    session = hub.get(call_sid)
                    if (
                        session
                        and session.result_announced
                        and spoken_update
                        in {TASK_DONE_SPOKEN, TASK_DONE_WITHOUT_HEARD_CODE}
                    ):
                        continue
                    if session and spoken_update in {
                        TASK_DONE_SPOKEN,
                        TASK_DONE_WITHOUT_HEARD_CODE,
                    }:
                        session.result_announced = True
                    await speak_canned(spoken_update)
                    continue

            if inflight is None and pending_prompt and call_sid:
                await handle_prompt(pending_prompt)
                pending_prompt = ""
                continue

            getter = asyncio.create_task(incoming.get())
            done, _unfinished = await asyncio.wait(
                {getter, inflight} if inflight is not None else {getter},
                return_when=asyncio.FIRST_COMPLETED,
            )

            if getter in done:
                raw = getter.result()
                if raw is None:
                    break
                handled = _handle_message(
                    raw,
                    call_sid=call_sid,
                    llm=llm,
                    pending_prompt=pending_prompt,
                    inflight=inflight,
                    interrupted_before_reply=interrupted_before_reply,
                )
                call_sid = handled.call_sid
                pending_prompt = handled.pending_prompt
                interrupted_before_reply = handled.interrupted_before_reply
            else:
                getter.cancel()
                try:
                    await getter
                except asyncio.CancelledError:
                    pass

            if inflight is not None and inflight in done:
                gen_id, reply = inflight.result()
                inflight = None
                stale = (
                    gen_id != generation
                    or bool(pending_prompt)
                    or interrupted_before_reply
                )
                if stale:
                    llm.mark_unspoken(call_sid)
                    logger.info(
                        "dropped stale reply call_sid=%s generation=%s",
                        call_sid,
                        gen_id,
                    )
                else:
                    task = hub.get(call_sid)
                    if (
                        task
                        and task.active
                        and claims_live_task_stopped(reply)
                    ):
                        logger.warning(
                            "blocked false stop claim call_sid=%s text=%r",
                            call_sid,
                            reply,
                        )
                        reply = TASK_STILL_RUNNING
                        llm.replace_last_spoken(call_sid, reply)
                        await speak(reply)
                    else:
                        await speak(reply)
                interrupted_before_reply = False
                if pending_prompt and call_sid:
                    await handle_prompt(pending_prompt)
                    pending_prompt = ""

    except Exception:
        logger.exception("websocket error call_sid=%s", call_sid)
    finally:
        reader_task.cancel()
        if update_waiter is not None:
            update_waiter.cancel()
        if inflight is not None:
            try:
                await inflight
            except Exception:
                logger.exception(
                    "in-flight reply failed during hangup call_sid=%s", call_sid
                )
        session = hub.get(call_sid)
        log = call_logs.get(call_sid)
        if session and session.active:
            await asyncio.to_thread(hangup_call, settings, session.outbound_sid)
            if log is not None:
                log.action("Hung up the gym call.")
        if session and session.stage == "done":
            if log is not None:
                log.gym_finished = True
        if session and session.stage == "failed":
            if log is not None:
                log.gym_failed = True
        if session and session.stage == "stopped":
            if log is not None:
                log.gym_stopped = True
        hub.drop(call_sid)
        llm.end(call_sid)
        call_logs.finish(call_sid)
        logger.info("websocket closed call_sid=%s", call_sid)


@app.websocket("/ws/task")
async def task_websocket(websocket: WebSocket) -> None:
    """Gym-side Conversation Relay: hear the menu, send digits, update the caller."""
    await websocket.accept()
    user_call_sid: str | None = None
    outbound_sid: str | None = None

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("ignored non-JSON task websocket message")
                continue
            if not isinstance(message, dict):
                continue

            msg_type = message.get("type")
            if msg_type == "setup":
                outbound_sid = str(message.get("callSid") or "") or None
                params = message.get("customParameters") or {}
                if isinstance(params, dict):
                    user_call_sid = str(params.get("userCallSid") or "") or None
                logger.info(
                    "task CR setup outbound_sid=%s user_call_sid=%s",
                    outbound_sid,
                    user_call_sid,
                )
                session = hub.get(user_call_sid)
                if session is None:
                    logger.warning("task setup without matching user call")
                    await websocket.send_text(json.dumps({"type": "end"}))
                    break
                if outbound_sid and not session.outbound_sid:
                    hub.bind_outbound(session.user_call_sid, outbound_sid)
                session.stage = "calling"
                session.spoken = TASK_CALLING_SPOKEN
                continue

            if msg_type == "prompt":
                if message.get("last") is False:
                    continue
                heard = str(message.get("voicePrompt", "") or "").strip()
                logger.info(
                    "task prompt user_call_sid=%s text=%r",
                    user_call_sid,
                    heard,
                )
                log = call_logs.get(user_call_sid)
                if log is not None and heard:
                    log.gym(heard)
                session = hub.get(user_call_sid)
                if session is None or not session.active:
                    continue
                action = session.navigator.on_prompt(heard)
                if action.digits:
                    await websocket.send_text(
                        json.dumps({"type": "sendDigits", "digits": action.digits})
                    )
                    logger.info(
                        "sent gym digits user_call_sid=%s digits=%s",
                        user_call_sid,
                        action.digits,
                    )
                    if log is not None:
                        log.sidecar_to_gym(f"Pressed {action.digits}.")
                if action.spoken_to_user == "menu":
                    hub.note(session, "menu", TASK_MENU_SPOKEN)
                elif action.spoken_to_user == "hold":
                    hub.note(session, "holding", TASK_HOLD_SPOKEN)
                if action.done:
                    done_spoken = (
                        TASK_DONE_SPOKEN
                        if session.navigator.heard_confirmation_code
                        else TASK_DONE_WITHOUT_HEARD_CODE
                    )
                    hub.note(session, "done", done_spoken)
                    if log is not None:
                        log.gym_finished = True
                    await websocket.send_text(json.dumps({"type": "end"}))
                    break
                continue

            if msg_type == "error":
                logger.error(
                    "task CR error user_call_sid=%s description=%s",
                    user_call_sid,
                    message.get("description"),
                )
                continue

            logger.info(
                "ignored task message type=%s user_call_sid=%s",
                msg_type,
                user_call_sid,
            )
    except WebSocketDisconnect:
        logger.info("task websocket disconnected user_call_sid=%s", user_call_sid)
    except Exception:
        logger.exception("task websocket error user_call_sid=%s", user_call_sid)
    finally:
        session = hub.get(user_call_sid)
        if session and session.active:
            hub.note(session, "failed", TASK_FAILED_SPOKEN)
            log = call_logs.get(user_call_sid)
            if log is not None:
                log.gym_failed = True
        logger.info("task websocket closed user_call_sid=%s", user_call_sid)


def _timer_matches(session: object, outbound_sid: str, attempt: int) -> bool:
    return bool(
        session
        and getattr(session, "attempt", None) == attempt
        and getattr(session, "outbound_sid", None) == outbound_sid
        and getattr(session, "active", False)
    )


async def _watch_task_timeouts(
    user_call_sid: str,
    outbound_sid: str,
    attempt: int,
) -> None:
    await asyncio.sleep(TASK_CONNECT_TIMEOUT_SECONDS)
    session = hub.get(user_call_sid)
    if (
        _timer_matches(session, outbound_sid, attempt)
        and session is not None
        and session.stage == "dialing"
    ):
        logger.warning("gym call never connected user_call_sid=%s", user_call_sid)
        await asyncio.to_thread(hangup_call, settings, outbound_sid)
        hub.note(session, "failed", TASK_FAILED_SPOKEN)
        log = call_logs.get(user_call_sid)
        if log is not None:
            log.gym_failed = True
            log.action("Hung up the gym call.")
        return

    await asyncio.sleep(TASK_TOTAL_TIMEOUT_SECONDS - TASK_CONNECT_TIMEOUT_SECONDS)
    session = hub.get(user_call_sid)
    if _timer_matches(session, outbound_sid, attempt) and session is not None:
        logger.warning("gym call timed out user_call_sid=%s", user_call_sid)
        await asyncio.to_thread(hangup_call, settings, session.outbound_sid)
        hub.note(session, "failed", TASK_FAILED_SPOKEN)
        log = call_logs.get(user_call_sid)
        if log is not None:
            log.gym_failed = True
            log.action("Hung up the gym call.")


async def _reply_in_thread(
    llm: GeminiSessions,
    call_sid: str,
    prompt: str,
    gen_id: int,
    context: str,
) -> tuple[int, str]:
    reply = await asyncio.to_thread(llm.reply, call_sid, prompt, context)
    return gen_id, reply


class _Handled:
    def __init__(
        self,
        call_sid: str | None,
        pending_prompt: str,
        interrupted_before_reply: bool,
        prompt_to_start: str | None = None,
    ) -> None:
        self.call_sid = call_sid
        self.pending_prompt = pending_prompt
        self.interrupted_before_reply = interrupted_before_reply
        self.prompt_to_start = prompt_to_start


def _handle_message(
    raw: str,
    *,
    call_sid: str | None,
    llm: GeminiSessions,
    pending_prompt: str,
    inflight: asyncio.Task[tuple[int, str]] | None,
    interrupted_before_reply: bool,
) -> _Handled:
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("ignored non-JSON websocket message call_sid=%s", call_sid)
        return _Handled(call_sid, pending_prompt, interrupted_before_reply)

    if not isinstance(message, dict):
        logger.warning("ignored non-object websocket message call_sid=%s", call_sid)
        return _Handled(call_sid, pending_prompt, interrupted_before_reply)

    msg_type = message.get("type")

    if msg_type == "setup":
        next_sid = message.get("callSid")
        if not next_sid:
            logger.warning("setup without callSid: %s", message)
            return _Handled(call_sid, pending_prompt, interrupted_before_reply)
        llm.start(str(next_sid))
        call_logs.start(str(next_sid))
        logger.info("CR setup call_sid=%s", next_sid)
        return _Handled(str(next_sid), pending_prompt, interrupted_before_reply)

    if msg_type == "prompt":
        if not call_sid:
            logger.warning("prompt before setup")
            return _Handled(call_sid, pending_prompt, interrupted_before_reply)
        if message.get("last") is False:
            logger.info(
                "partial prompt ignored call_sid=%s text=%r",
                call_sid,
                message.get("voicePrompt", ""),
            )
            return _Handled(call_sid, pending_prompt, interrupted_before_reply)
        user_prompt = str(message.get("voicePrompt", "") or "").strip()
        logger.info("prompt call_sid=%s text=%r", call_sid, user_prompt)
        if inflight is not None:
            combined = f"{pending_prompt} {user_prompt}".strip()
            return _Handled(call_sid, combined, interrupted_before_reply)
        return _Handled(
            call_sid,
            pending_prompt,
            interrupted_before_reply,
            prompt_to_start=user_prompt,
        )

    if msg_type == "interrupt":
        heard = str(message.get("utteranceUntilInterrupt", "") or "")
        logger.info(
            "interrupt call_sid=%s duration_ms=%s heard=%r",
            call_sid,
            message.get("durationUntilInterruptMs"),
            heard,
        )
        log = call_logs.get(call_sid)
        if log is not None:
            log.note_interrupt(heard)
        if inflight is None:
            llm.note_interrupt(call_sid, heard)
            return _Handled(call_sid, pending_prompt, interrupted_before_reply)
        return _Handled(call_sid, pending_prompt, True)

    if msg_type == "error":
        logger.error(
            "CR error call_sid=%s description=%s",
            call_sid,
            message.get("description"),
        )
        return _Handled(call_sid, pending_prompt, interrupted_before_reply)

    logger.info("ignored message type=%s call_sid=%s", msg_type, call_sid)
    return _Handled(call_sid, pending_prompt, interrupted_before_reply)


@app.get("/")
async def root() -> PlainTextResponse:
    return PlainTextResponse(
        "Sidecar Phase 2 is running. POST /twiml for the caller. "
        "POST /ivr for the mock gym. GET /health for status.\n"
    )


if __name__ == "__main__":
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc

    logger.info("Starting Sidecar on port %s", settings.port)
    logger.info("ConversationRelay WebSocket URL: %s", settings.ws_url)
    logger.info("Task calling configured: %s", settings.task_calling_configured)
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=False)
