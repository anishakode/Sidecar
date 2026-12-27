"""Sidecar Phase 3 — natural companion call plus mock gym task."""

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
    wants_gym_help,
    wants_keep_task,
    wants_recheck,
    wants_status,
    wants_stop_task,
    wants_yes,
)
from app.ivr import menu_twiml, welcome_twiml
from app.llm import GeminiSessions
from app.prompts import (
    CALLER_HINTS,
    SILENCE_GOODBYE,
    SILENCE_PROMPT,
    TASK_ALREADY_DONE,
    TASK_ALREADY_FAILED,
    TASK_ALREADY_RUNNING,
    TASK_ALREADY_STOPPED,
    TASK_ASK_TO_CANCEL,
    TASK_CALLING_SPOKEN,
    TASK_DIAL_FAILED,
    TASK_DONE_SPOKEN,
    TASK_DONE_WITHOUT_HEARD_CODE,
    TASK_FAILED_SPOKEN,
    TASK_HOLD_SPOKEN,
    TASK_KEEP_GOING,
    TASK_KEEP_HOLDING,
    TASK_MENU_SPOKEN,
    TASK_NOT_CONFIGURED,
    TASK_START_SPOKEN,
    TASK_STILL_RUNNING,
    TASK_STOPPED,
    TASK_TIMEOUT_SPOKEN,
    WELCOME_GREETING,
)
from app.security import (
    http_request_allowed,
    signatures_enabled,
    websocket_allowed,
)
from app.speech import claims_live_person, claims_live_task_stopped
from app.twiml import caller_relay_twiml, task_relay_twiml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sidecar")

settings = load_settings()
app = FastAPI(title="Sidecar", version="0.3.3")
sessions: GeminiSessions | None = None
hub = CallHub()

TASK_CONNECT_TIMEOUT_SECONDS = 25
TASK_TOTAL_TIMEOUT_SECONDS = 70
MENU_WAIT_SECONDS = 1.5
SILENCE_SECONDS = 8
RECONNECT_GRACE_SECONDS = 12
RECONNECTABLE_CLOSE_CODES = {1001, 1006, 1011, 1012, 1013}
RESULT_SPOKEN = {TASK_DONE_SPOKEN, TASK_DONE_WITHOUT_HEARD_CODE}

caller_generation: dict[str, int] = {}
pending_caller_cleanup: dict[str, asyncio.Task[None]] = {}
task_generation: dict[str, int] = {}
pending_task_cleanup: dict[str, asyncio.Task[None]] = {}
_next_connection_id = 0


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


def _forbidden() -> PlainTextResponse:
    return PlainTextResponse("Forbidden", status_code=403)


async def _reject_unsigned(request: Request) -> PlainTextResponse | None:
    if await http_request_allowed(settings, request):
        return None
    return _forbidden()


def _speech_seconds(text: str) -> float:
    words = max(1, len((text or "").split()))
    return max(2.5, words * 0.42)


def _speaker_event(message: dict[str, Any]) -> tuple[str, bool] | None:
    msg_type = str(message.get("type") or "")
    name = str(message.get("name") or "")
    if msg_type in {"agentSpeaking", "clientSpeaking"}:
        speaker = msg_type
        raw_value = message.get("value", message.get("speaking"))
    elif msg_type == "info" and name in {"agentSpeaking", "clientSpeaking"}:
        speaker = name
        raw_value = message.get("value")
    else:
        return None
    if isinstance(raw_value, bool):
        speaking = raw_value
    else:
        speaking = str(raw_value or "").strip().lower() in {"on", "true", "1", "start"}
    return speaker, speaking


def _claim_connection(registry: dict[str, int], pending: dict[str, asyncio.Task[None]], key: str) -> int:
    global _next_connection_id
    _next_connection_id += 1
    registry[key] = _next_connection_id
    task = pending.pop(key, None)
    if task is not None:
        task.cancel()
    return _next_connection_id


def _should_delay_cleanup(close_code: int | None) -> bool:
    return close_code is None or close_code in RECONNECTABLE_CLOSE_CODES


async def _finish_caller_session(call_sid: str | None, llm: GeminiSessions) -> None:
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
    if call_sid:
        caller_generation.pop(call_sid, None)
        pending_caller_cleanup.pop(call_sid, None)
    logger.info("caller session closed call_sid=%s", call_sid)


async def _delayed_caller_cleanup(
    call_sid: str,
    connection_id: int,
    llm: GeminiSessions,
) -> None:
    try:
        await asyncio.sleep(RECONNECT_GRACE_SECONDS)
    except asyncio.CancelledError:
        return
    if caller_generation.get(call_sid) != connection_id:
        return
    logger.warning("reconnect grace expired call_sid=%s", call_sid)
    await _finish_caller_session(call_sid, llm)


async def _fail_task_session(user_call_sid: str | None) -> None:
    session = hub.get(user_call_sid)
    if session and session.active:
        hub.note(session, "failed", TASK_FAILED_SPOKEN)
        log = call_logs.get(user_call_sid)
        if log is not None:
            log.gym_failed = True
    if user_call_sid:
        task_generation.pop(user_call_sid, None)
        pending_task_cleanup.pop(user_call_sid, None)
    logger.info("task session closed user_call_sid=%s", user_call_sid)


async def _delayed_task_cleanup(user_call_sid: str, connection_id: int) -> None:
    try:
        await asyncio.sleep(RECONNECT_GRACE_SECONDS)
    except asyncio.CancelledError:
        return
    if task_generation.get(user_call_sid) != connection_id:
        return
    logger.warning("task reconnect grace expired user_call_sid=%s", user_call_sid)
    await _fail_task_session(user_call_sid)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "sidecar",
        "phase": 3,
        "public_host_configured": bool(settings.public_host),
        "gemini_configured": bool(settings.google_api_key),
        "task_calling_configured": settings.task_calling_configured,
        "signatures_enabled": signatures_enabled(settings),
        "model": settings.gemini_model,
        "fallback_model": settings.gemini_fallback_model,
    }


@app.api_route("/twiml", methods=["GET", "POST"])
async def twiml_endpoint(request: Request) -> Response:
    """Return TwiML that connects the caller to Conversation Relay."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("twiml blocked: %s", exc)
        return _say_hangup(
            "Sidecar is not configured yet. Please check the environment settings and try again.",
            status_code=503,
        )

    return _twiml(
        caller_relay_twiml(
            ws_url=settings.ws_url,
            greeting=WELCOME_GREETING,
            provider=settings.tts_provider,
            voice=settings.tts_voice,
            hints=CALLER_HINTS,
        )
    )


@app.api_route("/twiml/task", methods=["GET", "POST"])
async def twiml_task(request: Request) -> Response:
    """Connect the outbound gym call to a listen-and-press Conversation Relay."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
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

    return _twiml(
        task_relay_twiml(
            ws_url=settings.task_ws_url,
            provider=settings.tts_provider,
            voice=settings.tts_voice,
            user_call_sid=user_call_sid,
        )
    )


@app.api_route("/ivr", methods=["GET", "POST"])
async def ivr_welcome(request: Request) -> Response:
    """Mock gym welcome menu. The gym number should webhook here."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    action = f"{settings.https_base}/ivr/menu" if settings.public_host else "/ivr/menu"
    home = f"{settings.https_base}/ivr" if settings.public_host else "/ivr"
    return _twiml(welcome_twiml(action, home))


@app.api_route("/ivr/menu", methods=["GET", "POST"])
async def ivr_menu(request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    digits = request.query_params.get("Digits") or ""
    if request.method == "POST":
        form = await request.form()
        digits = str(form.get("Digits") or digits)
    logger.info("gym menu digits=%r", digits)
    home = f"{settings.https_base}/ivr" if settings.public_host else "/ivr"
    return _twiml(menu_twiml(digits, home))


@app.post("/call-status")
async def call_status(request: Request) -> PlainTextResponse:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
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
    if not websocket_allowed(settings, websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    call_sid: str | None = None
    connection_id = 0
    llm = get_sessions()
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    inflight: asyncio.Task[tuple[int, str]] | None = None
    generation = 0
    pending_prompt = ""
    interrupted_before_reply = False
    awaiting_cancel_confirm = False
    update_waiter: asyncio.Task[str] | None = None
    last_spoken = ""
    result_replayed = False
    close_code: int | None = None
    silence_task: asyncio.Task[None] | None = None
    fallback_task: asyncio.Task[None] | None = None
    agent_speaking = False
    client_speaking = False
    saw_speaker_events = False
    silence_prompts = 0
    ending_call = False

    async def reader() -> None:
        nonlocal close_code
        try:
            while True:
                await incoming.put(await websocket.receive_text())
        except WebSocketDisconnect as exc:
            close_code = exc.code
            await incoming.put(None)
        except Exception:
            logger.exception("websocket reader failed call_sid=%s", call_sid)
            await incoming.put(None)

    reader_task = asyncio.create_task(reader())

    def gym_is_active() -> bool:
        session = hub.get(call_sid)
        return bool(session and session.active)

    def cancel_silence() -> None:
        nonlocal silence_task, fallback_task
        if silence_task is not None:
            silence_task.cancel()
            silence_task = None
        if fallback_task is not None:
            fallback_task.cancel()
            fallback_task = None

    def arm_silence() -> None:
        nonlocal silence_task
        if (
            ending_call
            or gym_is_active()
            or agent_speaking
            or client_speaking
            or inflight is not None
            or pending_prompt
        ):
            return
        if silence_task is None or silence_task.done():
            silence_task = asyncio.create_task(asyncio.sleep(SILENCE_SECONDS))

    def schedule_fallback_silence(text: str) -> None:
        nonlocal fallback_task
        if saw_speaker_events or gym_is_active() or ending_call:
            return
        if fallback_task is not None:
            fallback_task.cancel()

        async def _fallback() -> None:
            await asyncio.sleep(_speech_seconds(text))
            arm_silence()

        fallback_task = asyncio.create_task(_fallback())

    async def speak(text: str, *, interruptible: bool | None = None) -> None:
        nonlocal last_spoken
        cancel_silence()
        payload: dict[str, Any] = {"type": "text", "token": text, "last": True}
        if interruptible is not None:
            payload["interruptible"] = interruptible
        await websocket.send_text(json.dumps(payload))
        last_spoken = text
        logger.info("reply call_sid=%s text=%r", call_sid, text)
        log = call_logs.get(call_sid)
        if log is not None:
            log.sidecar(text)
        schedule_fallback_silence(text)

    async def speak_canned(text: str, *, interruptible: bool | None = None) -> None:
        await speak(text, interruptible=interruptible)
        llm.remember_spoken(call_sid, text)

    async def replay_unheard_result(heard: str) -> None:
        nonlocal result_replayed
        if result_replayed or last_spoken not in RESULT_SPOKEN:
            return
        heard_text = (heard or "").strip().lower()
        if heard_text and "confirmation" in heard_text:
            return
        result_replayed = True
        logger.info("replaying unheard gym result call_sid=%s", call_sid)
        await speak_canned(last_spoken, interruptible=False)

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
        nonlocal inflight, awaiting_cancel_confirm, silence_prompts
        if not call_sid:
            return
        silence_prompts = 0
        cancel_silence()
        task = hub.get(call_sid)
        log = call_logs.get(call_sid)
        start_cancel = wants_gym_cancel(prompt) or (
            awaiting_cancel_confirm and wants_yes(prompt)
        )
        retry_failed = bool(
            task
            and task.stage == "failed"
            and (wants_recheck(prompt) or wants_yes(prompt) or wants_gym_cancel(prompt))
        )
        if log is not None and prompt:
            log.you(prompt)
            if start_cancel:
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
        if task and task.active and wants_keep_task(prompt):
            keep_spoken = (
                TASK_KEEP_HOLDING if task.stage == "holding" else TASK_KEEP_GOING
            )
            await speak_canned(keep_spoken)
            return
        if (
            start_cancel
            or retry_failed
            or (task and task.cancellation_complete and wants_recheck(prompt))
        ):
            awaiting_cancel_confirm = False
            if task and task.active:
                await speak_canned(TASK_ALREADY_RUNNING)
                return
            if (
                task
                and task.cancellation_complete
                and not wants_recheck(prompt)
                and not retry_failed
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
        if awaiting_cancel_confirm and not wants_yes(prompt):
            awaiting_cancel_confirm = False
        if wants_gym_help(prompt) and not (task and task.active):
            awaiting_cancel_confirm = True
            await speak_canned(TASK_ASK_TO_CANCEL)
            return
        inflight = await start_reply(prompt)

    def apply_handled(handled: _Handled) -> None:
        nonlocal call_sid, pending_prompt, interrupted_before_reply
        nonlocal connection_id, agent_speaking, client_speaking
        nonlocal saw_speaker_events, silence_prompts
        call_sid = handled.call_sid
        pending_prompt = handled.pending_prompt
        interrupted_before_reply = handled.interrupted_before_reply
        if handled.setup and call_sid:
            connection_id = _claim_connection(
                caller_generation,
                pending_caller_cleanup,
                call_sid,
            )
            if not saw_speaker_events:
                schedule_fallback_silence(WELCOME_GREETING)
        if handled.prompt_seen:
            silence_prompts = 0
            cancel_silence()
        if handled.speaker_event:
            saw_speaker_events = True
            speaker, speaking = handled.speaker_event
            if speaker == "agentSpeaking":
                agent_speaking = speaking
            else:
                client_speaking = speaking
            if speaking:
                cancel_silence()
            elif not agent_speaking and not client_speaking:
                arm_silence()

    async def handle_silence() -> bool:
        nonlocal silence_prompts, ending_call, silence_task
        silence_task = None
        if ending_call or gym_is_active() or agent_speaking or client_speaking:
            return False
        if silence_prompts == 0:
            silence_prompts = 1
            logger.info("silence re-prompt call_sid=%s", call_sid)
            await speak_canned(SILENCE_PROMPT)
            return False
        logger.info("silence hangup call_sid=%s", call_sid)
        await speak_canned(SILENCE_GOODBYE)
        ending_call = True
        try:
            await websocket.send_text(json.dumps({"type": "end"}))
        except Exception:
            logger.exception("could not end silent call call_sid=%s", call_sid)
        return True

    try:
        while True:
            if inflight is None and not pending_prompt:
                waiters: set[asyncio.Task[Any]] = {asyncio.create_task(incoming.get())}
                getter = next(iter(waiters))
                session = hub.get(call_sid)
                if session is not None and update_waiter is None:
                    update_waiter = asyncio.create_task(session.updates.get())
                    waiters.add(update_waiter)
                if silence_task is not None:
                    waiters.add(silence_task)
                if fallback_task is not None:
                    waiters.add(fallback_task)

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
                    apply_handled(handled)
                    if handled.interrupt_now:
                        await replay_unheard_result(handled.interrupt_heard)
                    if handled.prompt_to_start:
                        await handle_prompt(handled.prompt_to_start)
                    continue

                getter.cancel()
                try:
                    await getter
                except asyncio.CancelledError:
                    pass

                if update_waiter in done:
                    spoken_update = update_waiter.result()
                    update_waiter = None
                    session = hub.get(call_sid)
                    if (
                        session
                        and session.result_announced
                        and spoken_update
                        in {TASK_DONE_SPOKEN, TASK_DONE_WITHOUT_HEARD_CODE}
                    ):
                        continue
                    if session and spoken_update in RESULT_SPOKEN:
                        session.result_announced = True
                    await speak_canned(
                        spoken_update,
                        interruptible=False if spoken_update in RESULT_SPOKEN else None,
                    )
                    if not gym_is_active():
                        arm_silence()
                    continue

                if fallback_task is not None and fallback_task in done:
                    try:
                        fallback_task.result()
                    except asyncio.CancelledError:
                        fallback_task = None
                        continue
                    fallback_task = None
                    arm_silence()
                    continue

                if silence_task is not None and silence_task in done:
                    try:
                        silence_task.result()
                    except asyncio.CancelledError:
                        silence_task = None
                        continue
                    if await handle_silence():
                        break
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
                apply_handled(handled)
                if handled.interrupt_now:
                    await replay_unheard_result(handled.interrupt_heard)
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
                    elif (
                        task
                        and task.active
                        and claims_live_person(reply)
                    ):
                        logger.warning(
                            "blocked invented gym person call_sid=%s text=%r",
                            call_sid,
                            reply,
                        )
                        reply = (
                            TASK_KEEP_HOLDING
                            if task.stage == "holding"
                            else TASK_STILL_RUNNING
                        )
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
        cancel_silence()
        if update_waiter is not None:
            update_waiter.cancel()
        if inflight is not None:
            try:
                await inflight
            except Exception:
                logger.exception(
                    "in-flight reply failed during hangup call_sid=%s", call_sid
                )
        if call_sid and caller_generation.get(call_sid) not in {None, connection_id}:
            logger.info("caller websocket superseded call_sid=%s", call_sid)
        elif (
            call_sid
            and connection_id
            and not ending_call
            and _should_delay_cleanup(close_code)
        ):
            pending_caller_cleanup[call_sid] = asyncio.create_task(
                _delayed_caller_cleanup(call_sid, connection_id, llm)
            )
            logger.info(
                "waiting for caller reconnect call_sid=%s close_code=%s",
                call_sid,
                close_code,
            )
        else:
            await _finish_caller_session(call_sid, llm)
        logger.info("websocket closed call_sid=%s", call_sid)


@app.websocket("/ws/task")
async def task_websocket(websocket: WebSocket) -> None:
    """Gym-side Conversation Relay: hear the menu, send digits, update the caller."""
    if not websocket_allowed(settings, websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    user_call_sid: str | None = None
    outbound_sid: str | None = None
    connection_id = 0
    close_code: int | None = None
    menu_wait: asyncio.Task[None] | None = None

    async def apply_nav_action(action: object) -> bool:
        session = hub.get(user_call_sid)
        if session is None or not session.active:
            return False
        log = call_logs.get(user_call_sid)
        digits = getattr(action, "digits", None)
        if digits:
            await websocket.send_text(
                json.dumps({"type": "sendDigits", "digits": digits})
            )
            logger.info(
                "sent gym digits user_call_sid=%s digits=%s",
                user_call_sid,
                digits,
            )
            if log is not None:
                log.sidecar_to_gym(f"Pressed {digits}.")
        spoken_to_user = getattr(action, "spoken_to_user", None)
        if spoken_to_user == "menu":
            hub.note(session, "menu", TASK_MENU_SPOKEN)
        elif spoken_to_user == "hold":
            hub.note(session, "holding", TASK_HOLD_SPOKEN)
        if getattr(action, "done", False):
            done_spoken = (
                TASK_DONE_SPOKEN
                if session.navigator.heard_confirmation_code
                else TASK_DONE_WITHOUT_HEARD_CODE
            )
            hub.note(session, "done", done_spoken)
            if log is not None:
                log.gym_finished = True
            await websocket.send_text(json.dumps({"type": "end"}))
            return True
        return False

    async def press_menu_after_wait() -> None:
        try:
            await asyncio.sleep(MENU_WAIT_SECONDS)
            session = hub.get(user_call_sid)
            if session is None or not session.active:
                return
            logger.info(
                "pressing gym menu after wait user_call_sid=%s heard=%r",
                user_call_sid,
                session.navigator.heard_menu,
            )
            await apply_nav_action(session.navigator.press_menu_now())
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "gym menu wait failed user_call_sid=%s",
                user_call_sid,
            )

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
                reconnect = str(message.get("connectionType") or "") == "reconnect"
                logger.info(
                    "task CR setup outbound_sid=%s user_call_sid=%s reconnect=%s",
                    outbound_sid,
                    user_call_sid,
                    reconnect,
                )
                session = hub.get(user_call_sid)
                if session is None:
                    logger.warning("task setup without matching user call")
                    await websocket.send_text(json.dumps({"type": "end"}))
                    break
                if user_call_sid:
                    connection_id = _claim_connection(
                        task_generation,
                        pending_task_cleanup,
                        user_call_sid,
                    )
                if outbound_sid and not session.outbound_sid:
                    hub.bind_outbound(session.user_call_sid, outbound_sid)
                if not reconnect and session.stage in {"starting", "dialing"}:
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
                if menu_wait is not None:
                    menu_wait.cancel()
                    try:
                        await menu_wait
                    except asyncio.CancelledError:
                        pass
                    menu_wait = None
                action = session.navigator.on_prompt(heard)
                if action.wait_for_menu:
                    logger.info(
                        "waiting for full gym menu user_call_sid=%s heard=%r",
                        user_call_sid,
                        session.navigator.heard_menu,
                    )
                    menu_wait = asyncio.create_task(press_menu_after_wait())
                    continue
                finished = await apply_nav_action(action)
                if finished:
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
    except WebSocketDisconnect as exc:
        close_code = exc.code
        logger.info("task websocket disconnected user_call_sid=%s", user_call_sid)
    except Exception:
        logger.exception("task websocket error user_call_sid=%s", user_call_sid)
    finally:
        if menu_wait is not None:
            menu_wait.cancel()
        if (
            user_call_sid
            and connection_id
            and task_generation.get(user_call_sid) not in {None, connection_id}
        ):
            logger.info(
                "task websocket superseded user_call_sid=%s",
                user_call_sid,
            )
        elif (
            user_call_sid
            and connection_id
            and _should_delay_cleanup(close_code)
            and hub.get(user_call_sid) is not None
            and hub.get(user_call_sid).active
        ):
            pending_task_cleanup[user_call_sid] = asyncio.create_task(
                _delayed_task_cleanup(user_call_sid, connection_id)
            )
            logger.info(
                "waiting for task reconnect user_call_sid=%s close_code=%s",
                user_call_sid,
                close_code,
            )
        else:
            await _fail_task_session(user_call_sid)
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
        hub.note(session, "failed", TASK_TIMEOUT_SPOKEN)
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
        hub.note(session, "failed", TASK_TIMEOUT_SPOKEN)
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
        interrupt_now: bool = False,
        interrupt_heard: str = "",
        setup: bool = False,
        prompt_seen: bool = False,
        speaker_event: tuple[str, bool] | None = None,
    ) -> None:
        self.call_sid = call_sid
        self.pending_prompt = pending_prompt
        self.interrupted_before_reply = interrupted_before_reply
        self.prompt_to_start = prompt_to_start
        self.interrupt_now = interrupt_now
        self.interrupt_heard = interrupt_heard
        self.setup = setup
        self.prompt_seen = prompt_seen
        self.speaker_event = speaker_event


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
    speaker_event = _speaker_event(message)

    if msg_type == "setup":
        next_sid = message.get("callSid")
        if not next_sid:
            logger.warning("setup without callSid: %s", message)
            return _Handled(call_sid, pending_prompt, interrupted_before_reply)
        reconnect = str(message.get("connectionType") or "") == "reconnect"
        llm.start(str(next_sid), reconnect=reconnect)
        call_logs.start(str(next_sid))
        logger.info(
            "CR setup call_sid=%s reconnect=%s attempt=%s",
            next_sid,
            reconnect,
            message.get("reconnectAttempt"),
        )
        return _Handled(
            str(next_sid),
            pending_prompt,
            interrupted_before_reply,
            setup=True,
        )

    if speaker_event is not None:
        logger.info(
            "speaker event call_sid=%s name=%s speaking=%s",
            call_sid,
            speaker_event[0],
            speaker_event[1],
        )
        return _Handled(
            call_sid,
            pending_prompt,
            interrupted_before_reply,
            speaker_event=speaker_event,
        )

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
            return _Handled(
                call_sid,
                pending_prompt,
                interrupted_before_reply,
                prompt_seen=True,
            )
        user_prompt = str(message.get("voicePrompt", "") or "").strip()
        logger.info("prompt call_sid=%s text=%r", call_sid, user_prompt)
        if inflight is not None:
            combined = f"{pending_prompt} {user_prompt}".strip()
            return _Handled(
                call_sid,
                combined,
                interrupted_before_reply,
                prompt_seen=True,
            )
        return _Handled(
            call_sid,
            pending_prompt,
            interrupted_before_reply,
            prompt_to_start=user_prompt,
            prompt_seen=True,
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
            return _Handled(
                call_sid,
                pending_prompt,
                interrupted_before_reply,
                interrupt_now=True,
                interrupt_heard=heard,
                prompt_seen=True,
            )
        return _Handled(
            call_sid,
            pending_prompt,
            True,
            interrupt_now=True,
            interrupt_heard=heard,
            prompt_seen=True,
        )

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
        "Sidecar Phase 3C is running. POST /twiml for the caller. "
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
    logger.info("Twilio signatures enabled: %s", signatures_enabled(settings))
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=False)
