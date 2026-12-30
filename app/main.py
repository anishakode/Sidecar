"""Sidecar Phase 4C: the caller stays with Sidecar while it works a company call."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import xml.sax.saxutils as xml_escape
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, Response

from app.agent import HOLD_LINE_TO_COMPANY, Decision, TaskAgent
from app.agent_llm import GeminiDecider
from app.call_log import call_logs
from app.calls import CallHub, TaskSession, Update, hangup_call, place_gym_call
from app.company import REP_GREETING, REP_HINTS, LayoutBook
from app.config import load_settings
from app.crm import crm
from app.dashboard import Dashboard, QuietPolling, task_snapshot
from app.goals import GOALS, GYM_CANCEL, Goal
from app.intent import (
    is_answer,
    mentioned_task,
    requested_task,
    wants_end_call,
    wants_gym_cancel,
    wants_pharmacy_refill,
    wants_keep_task,
    wants_recheck,
    wants_repeat,
    wants_result_again,
    wants_retry,
    wants_status,
    wants_stop_task,
    wants_yes,
)
from app.ivr import (
    choose_twiml,
    node_twiml,
    pharmacy_choose_twiml,
    pharmacy_entry_twiml,
    pharmacy_welcome_twiml,
    queue_twiml,
    welcome_twiml,
)
from app.limits import CallLimits
from app.llm import GeminiSessions
from app.pharmacy import DEMO_RX, PHARMACIST_GREETING, PHARMACIST_HINTS, Pharmacist, PharmacyBook
from app.prompts import (
    CALLER_GOODBYE,
    CALLER_HINTS,
    SILENCE_AFTER_RESULT,
    SILENCE_AFTER_TASK,
    SILENCE_GOODBYE,
    SILENCE_PROMPT,
    TASK_ALREADY_DONE_PREFIX,
    TASK_ALREADY_DONE_SUFFIX,
    TASK_ALREADY_FAILED,
    TASK_ALREADY_RUNNING,
    TASK_ALREADY_STOPPED,
    TASK_ANSWER_ACK,
    TASK_WHICH,
    for_company,
    TASK_CALLING_SPOKEN,
    TASK_DIAL_FAILED,
    TASK_DROPPED_SPOKEN,
    TASK_FAILED_SPOKEN,
    TASK_KEEP_GOING,
    TASK_KEEP_HOLDING,
    TASK_NOT_CONFIGURED,
    TASK_QUESTION_REASK,
    TASK_QUESTION_WAITING,
    FALLBACK_SPOKEN,
    TASK_SMS_FAILED,
    TASK_SMS_FAILED_NO_REFERENCE,
    TASK_SMS_ON_ITS_WAY,
    TASK_SMS_RECEIPT,
    TASK_SMS_SENT,
    TASK_SMS_UNAVAILABLE,
    TASK_SMS_UNAVAILABLE_NO_REFERENCE,
    TASK_START_SPOKEN,
    TASK_STILL_RUNNING,
    TASK_STOPPED,
    TASK_TIMEOUT_SPOKEN,
    WELCOME_GREETING,
)
from app.rep import GymRep
from app.security import (
    http_request_allowed,
    signatures_enabled,
    websocket_allowed,
)
from app.sms import receipt_text, receipt_unreachable, send_receipt
from app.speech import claims_live_person, claims_live_task_stopped
from app.twiml import caller_relay_twiml, rep_relay_connect, task_relay_twiml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sidecar")

settings = load_settings()
app = FastAPI(title="Sidecar", version="0.4.1")
sessions: GeminiSessions | None = None
decider: GeminiDecider | None = None
hub = CallHub()
layouts = LayoutBook(shuffle=settings.shuffle_menus)
pharmacy_layouts = PharmacyBook(shuffle=settings.shuffle_menus)
dashboard = Dashboard(settings.dashboard_token)
limits = CallLimits()

TASK_CONNECT_TIMEOUT_SECONDS = 25
TASK_TOTAL_TIMEOUT_SECONDS = 300
MENU_SETTLE_SECONDS = 1.5
PERSON_SETTLE_SECONDS = 0.9
PERSON_MIDTURN_SETTLE_SECONDS = 2.2
REP_SETTLE_SECONDS = 1.3
REP_UNCLEAR_SECONDS = 5
ANSWER_SETTLE_SECONDS = 1.6
ANSWER_INCOMPLETE_EXTRA_SECONDS = 2.5
ANSWER_MAX_WAIT_SECONDS = 8
MAX_TURN_SECONDS = 20
COMPANY_QUIET_SECONDS = 0.7
COMPANY_QUIET_MAX_WAIT_SECONDS = 8
COMPANY_SILENCE_SECONDS = 7
RELAY_OVERLAP_SECONDS = 1.5
UNFINISHED_SPEECH_SECONDS = 2.5
SILENCE_SECONDS = 8
CALLER_REPLY_SECONDS = 12
GOODBYE_MARGIN_SECONDS = 1.5
GOODBYE_MAX_EXTRA_SECONDS = 3
GOODBYE_TAIL_SECONDS = 0.3
RESULT_REPLAY_MARGIN_SECONDS = 4
REQUEST_JOIN_SECONDS = 10
REP_PATIENCE_SECONDS = 30
RECONNECT_GRACE_SECONDS = 12
RECONNECTABLE_CLOSE_CODES = {1001, 1006, 1011, 1012, 1013}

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


def get_decider() -> GeminiDecider | None:
    global decider
    if not settings.agent_use_gemini or not settings.google_api_key:
        return None
    if decider is None:
        decider = GeminiDecider(
            settings.google_api_key,
            settings.agent_model,
            settings.gemini_model,
        )
    return decider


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


def _is_partial_prompt(raw: str) -> bool:
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        return False
    return isinstance(message, dict) and message.get("type") == "prompt" and message.get("last") is False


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


def _task_note(session: TaskSession | None) -> str:
    if session is None:
        return ""
    goal = session.agent.goal
    latest = for_company(session.spoken, goal.company, goal.short)
    parts = [f"company={goal.company}", f"stage={session.stage}", f"latest update: {latest}"]
    if session.pending_question:
        parts.append(f"the {goal.short} is waiting for the caller to answer: {session.pending_question}")
    if session.agent.person_seen and session.active:
        who = session.agent.rep_name or f"a {goal.short} team member"
        parts.append(f"{who} from the {goal.short} is on the line")
    if session.agent.open_offer and not session.agent.offer_decided:
        parts.append(f"the {goal.short}'s offer, word for word: {session.agent.open_offer}")
    if session.result_line:
        parts.append(f"result: {session.result_line}")
    return "; ".join(parts)


def _already_done_line(session: TaskSession) -> str:
    result = session.result_line.removeprefix("Done.").strip()
    return " ".join(
        part for part in (TASK_ALREADY_DONE_PREFIX, result, TASK_ALREADY_DONE_SUFFIX) if part
    )


async def _finish_caller_session(call_sid: str | None, llm: GeminiSessions) -> None:
    limits.release(call_sid)
    session = hub.get(call_sid)
    log = call_logs.get(call_sid)
    left_mid_task = bool(session and session.active)
    if session and session.active:
        await asyncio.to_thread(hangup_call, settings, session.outbound_sid)
        if log is not None:
            log.action("Hung up the gym call.")
    if session and log is not None:
        if session.stage == "done":
            log.gym_finished = True
        if session.stage == "failed":
            log.gym_failed = True
        if session.stage == "stopped":
            log.gym_stopped = True
        log.task = task_snapshot(session)
        if left_mid_task and session.stage != "done":
            log.task.update(stage="stopped", question="", status="The caller hung up before the task finished.")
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
        hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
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


async def _send_receipt(session: TaskSession) -> None:
    agent = session.agent
    decisions = [f"You chose: {agent.offer_answer}"] if agent.offer_answer and not agent.result_detail else []
    body = receipt_text(
        company=agent.goal.company,
        outcome=agent.result_outcome,
        reference=agent.result_reference,
        decisions=decisions[-1:],
        detail=agent.result_detail,
    )
    board = call_logs.get(session.user_call_sid)
    if receipt_unreachable(settings, session.caller_number):
        reason = "not available for this number in the demo"
        if board is not None:
            board.receipt = {"status": "skipped", "body": body, "reason": reason}
            board.action(f"Text receipt not sent: {reason}.")
        hub.tell(
            session,
            TASK_SMS_UNAVAILABLE if agent.result_reference else TASK_SMS_UNAVAILABLE_NO_REFERENCE,
        )
        return
    sending = {"status": "sending", "body": body, "reason": ""}
    if board is not None:
        board.receipt = sending
    sent, reason = await asyncio.to_thread(send_receipt, settings, session.caller_number, body)
    if board is not None and board.receipt is sending:
        status = ("delivered" if reason == "delivered" else "sent") if sent else "failed"
        board.receipt = {"status": status, "body": body, "reason": reason}
    log = call_logs.get(session.user_call_sid)
    if log is not None:
        log.action(f"Text receipt {'sent' if sent else 'not sent'}: {reason}.")
        log.sms_sent = sent
    reference = agent.result_reference
    if sent:
        if not reference:
            hub.tell(session, TASK_SMS_RECEIPT)
        else:
            hub.tell(session, TASK_SMS_SENT if reason == "delivered" else TASK_SMS_ON_ITS_WAY)
    elif session.caller_number and settings.sms_receipts:
        hub.tell(session, TASK_SMS_FAILED if reference else TASK_SMS_FAILED_NO_REFERENCE)


# ---------------------------------------------------------------- health


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "sidecar",
        "phase": "4C",
        "public_host_configured": bool(settings.public_host),
        "gemini_configured": bool(settings.google_api_key),
        "task_calling_configured": settings.task_calling_configured,
        "pharmacy_configured": bool(settings.mock_pharmacy_number),
        "signatures_enabled": signatures_enabled(settings),
        "model": settings.gemini_model,
        "agent_model": settings.agent_model if settings.agent_use_gemini else "rules only",
        "shuffle_menus": settings.shuffle_menus,
        "sms_receipts": settings.sms_receipts,
        "call_limits": settings.call_limits_on,
    }


# ---------------------------------------------------------------- caller TwiML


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

    if settings.call_limits_on:
        refusal = await limits.admit(settings, await _form_value(request, "CallSid"))
        if refusal:
            return _say_hangup(refusal)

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
    """Connect the outbound company call to Sidecar's task Conversation Relay."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    # An unread request body makes the socket close with a reset, which can lose this response.
    # form() is cached, so this is safe after the signature check has already read it.
    await request.form()
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("task twiml blocked: %s", exc)
        return _say_hangup("Sidecar is not configured yet.", status_code=503)

    user_call_sid = (request.query_params.get("userCallSid") or "").strip()
    if not user_call_sid:
        logger.warning("task twiml missing userCallSid")
        return _say_hangup("Sidecar could not match this call.")

    session = hub.get(user_call_sid)
    return _twiml(
        task_relay_twiml(
            ws_url=settings.task_ws_url,
            provider=settings.tts_provider,
            voice=settings.tts_voice,
            user_call_sid=user_call_sid,
            hints=(session.agent.goal if session else GYM_CANCEL).hints,
        )
    )


# ---------------------------------------------------------------- mock gym line


def _ivr_base() -> str:
    return settings.https_base if settings.public_host else ""


async def _form_value(request: Request, name: str) -> str:
    value = request.query_params.get(name) or ""
    if request.method == "POST":
        form = await request.form()
        value = str(form.get(name) or value)
    return value.strip()


async def _company_line_closed(request: Request, goal_id: str) -> Response | None:
    """The mock companies only answer Sidecar while it is calling them."""
    if not (signatures_enabled(settings) and settings.twilio_from_number):
        return None
    caller = await _form_value(request, "From")
    if caller == settings.twilio_from_number and hub.expecting(goal_id):
        return None
    logger.warning("turned away an outside call to the mock %s line", goal_id)
    return _twiml('<?xml version="1.0" encoding="UTF-8"?><Response><Reject/></Response>')


@app.api_route("/ivr", methods=["GET", "POST"])
async def ivr_welcome(request: Request) -> Response:
    """Northline Gym welcome and main menu. The gym number webhooks here."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    closed = await _company_line_closed(request, "gym")
    if closed is not None:
        return closed
    call_sid = await _form_value(request, "CallSid")
    layout = layouts.get(call_sid)
    logger.info("gym line answered call_sid=%s queue_key=%s", call_sid, layout.queue_key)
    return _twiml(welcome_twiml(layout, _ivr_base()))


@app.api_route("/ivr/node/{node}", methods=["GET", "POST"])
async def ivr_node(node: str, request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    layout = layouts.get(await _form_value(request, "CallSid"))
    if node not in layout.keys:
        return _twiml(welcome_twiml(layout, _ivr_base()))
    return _twiml(node_twiml(layout, node, _ivr_base(), again=bool(request.query_params.get("again"))))


@app.api_route("/ivr/choose/{node}", methods=["GET", "POST"])
async def ivr_choose(node: str, request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    layout = layouts.get(await _form_value(request, "CallSid"))
    digits = await _form_value(request, "Digits")
    logger.info("gym menu node=%s digits=%r target=%s", node, digits, layout.resolve(node, digits) if node in layout.keys else None)
    if node not in layout.keys:
        return _twiml(welcome_twiml(layout, _ivr_base()))
    return _twiml(choose_twiml(layout, node, digits, _ivr_base()))


@app.api_route("/ivr/queue", methods=["GET", "POST"])
async def ivr_queue(request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    layout = layouts.get(await _form_value(request, "CallSid"))
    digits = await _form_value(request, "Digits")
    logger.info("gym queue digits=%r wanted=%s", digits, layout.queue_key)
    relay = rep_relay_connect(
        ws_url=settings.rep_ws_url,
        greeting=REP_GREETING,
        provider=settings.tts_provider,
        voice=settings.rep_tts_voice,
        hints=REP_HINTS,
    )
    return _twiml(queue_twiml(layout, digits, _ivr_base(), rep_relay=relay))


# ---------------------------------------------------------------- mock pharmacy line


@app.api_route("/pharmacy", methods=["GET", "POST"])
async def pharmacy_welcome(request: Request) -> Response:
    """Riverside Pharmacy welcome and menu. The pharmacy number webhooks here."""
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    closed = await _company_line_closed(request, "pharmacy")
    if closed is not None:
        return closed
    call_sid = await _form_value(request, "CallSid")
    logger.info("pharmacy line answered call_sid=%s", call_sid)
    return _twiml(pharmacy_welcome_twiml(pharmacy_layouts.get(call_sid), _ivr_base()))


@app.api_route("/pharmacy/menu", methods=["GET", "POST"])
async def pharmacy_menu(request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    layout = pharmacy_layouts.get(await _form_value(request, "CallSid"))
    return _twiml(pharmacy_welcome_twiml(layout, _ivr_base(), again=True))


@app.api_route("/pharmacy/choose", methods=["GET", "POST"])
async def pharmacy_choose(request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    layout = pharmacy_layouts.get(await _form_value(request, "CallSid"))
    digits = await _form_value(request, "Digits")
    logger.info("pharmacy menu digits=%r target=%s", digits, layout.resolve(digits))
    return _twiml(pharmacy_choose_twiml(layout, digits, _ivr_base()))


@app.api_route("/pharmacy/entry", methods=["GET", "POST"])
async def pharmacy_entry(request: Request) -> Response:
    rejected = await _reject_unsigned(request)
    if rejected is not None:
        return rejected
    call_sid = await _form_value(request, "CallSid")
    digits = await _form_value(request, "Digits")
    found = digits.rstrip("#") == DEMO_RX
    misses = 0 if found else pharmacy_layouts.miss(call_sid)
    logger.info("pharmacy entry digits=%r found=%s misses=%s", digits, found, misses)
    relay = rep_relay_connect(
        ws_url=f"wss://{settings.public_host}/ws/pharmacist",
        greeting=PHARMACIST_GREETING,
        provider=settings.tts_provider,
        voice=settings.rep_tts_voice,
        hints=PHARMACIST_HINTS,
    )
    return _twiml(pharmacy_entry_twiml(digits, _ivr_base(), rep_relay=relay, misses=misses))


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
    if session is None or session.outbound_sid != outbound_sid or not session.active:
        return PlainTextResponse("ok")
    spoken = ""
    if status in {"busy", "failed", "no-answer", "canceled"}:
        spoken = TASK_FAILED_SPOKEN
    elif status == "completed" and session.stage in {"starting", "dialing"}:
        logger.warning(
            "gym call ended before Sidecar joined it user_call_sid=%s",
            session.user_call_sid,
        )
        spoken = TASK_DROPPED_SPOKEN
    if spoken:
        hub.note(session, "failed", spoken, kind="failed")
        log = call_logs.get(session.user_call_sid)
        if log is not None:
            log.gym_failed = True
            if spoken == TASK_DROPPED_SPOKEN:
                log.action("The gym call ended before Sidecar joined it.")
    return PlainTextResponse("ok")


# ---------------------------------------------------------------- caller line


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Caller Conversation Relay: prompts in, spoken replies and task updates out."""
    if not websocket_allowed(settings, websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    call_sid: str | None = None
    caller_number = ""
    connection_id = 0
    llm = get_sessions()
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    inflight: asyncio.Task[tuple[int, str]] | None = None
    generation = 0
    pending_prompt = ""
    interrupted_before_reply = False
    awaiting_cancel_confirm = False
    offered_goal: Goal = GYM_CANCEL
    update_waiter: asyncio.Task[Update] | None = None
    last_spoken = ""
    last_spoken_kind = ""
    result_replayed = False
    playing_result = ""
    result_until = 0.0
    chat_prompt = ""
    chat_prompt_at = 0.0
    chat_unanswered = False
    close_code: int | None = None
    silence_task: asyncio.Task[None] | None = None
    fallback_task: asyncio.Task[None] | None = None
    agent_speaking = False
    client_speaking = False
    saw_speaker_events = False
    silence_prompts = 0
    reasked_question = ""
    ending_call = False
    answer_parts: list[str] = []
    answer_flush: asyncio.Task[None] | None = None
    answering_for = 0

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

    async def relay_answer_after_pause() -> None:
        """Send the caller's answer to the company once they stop talking, so a split answer stays whole."""
        nonlocal answer_flush
        await asyncio.sleep(ANSWER_SETTLE_SECONDS)
        give_up = time.monotonic() + ANSWER_MAX_WAIT_SECONDS
        while client_speaking and time.monotonic() < give_up:
            await asyncio.sleep(0.2)
        task = hub.get(call_sid)
        if task is not None and task.pending_question and task.agent.needs_follow_up(task.pending_question, " ".join(answer_parts)):
            await asyncio.sleep(ANSWER_INCOMPLETE_EXTRA_SECONDS)
        answer_flush = None
        text = " ".join(answer_parts).strip()
        answer_parts.clear()
        task = hub.get(call_sid)
        if not text or task is None or not task.active or not task.pending_question:
            return
        if task.agent.replaced_questions != answering_for:
            logger.info("dropped an answer to a replaced question call_sid=%s", call_sid)
            return
        follow_up_coming = task.agent.needs_follow_up(task.pending_question, text)
        typing_number = task.agent.is_entry_question(task.pending_question)
        hub.answer(task, text)
        log = call_logs.get(call_sid)
        if log is not None:
            log.answered += 1
            log.action("Passed the caller's answer to the gym.")
        if not follow_up_coming and not typing_number:
            await speak_canned(TASK_ANSWER_ACK)

    reader_task = asyncio.create_task(reader())

    def gym_is_active() -> bool:
        session = hub.get(call_sid)
        return bool(session and session.active)

    def open_question() -> str:
        session = hub.get(call_sid)
        if session and session.active and session.pending_question:
            return session.pending_question
        return ""

    def silence_watch_allowed() -> bool:
        if not gym_is_active():
            return True
        question = open_question()
        return bool(question) and question != reasked_question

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
            or not silence_watch_allowed()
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
        if saw_speaker_events or not silence_watch_allowed() or ending_call:
            return
        if fallback_task is not None:
            fallback_task.cancel()

        async def _fallback() -> None:
            await asyncio.sleep(_speech_seconds(text))
            arm_silence()

        fallback_task = asyncio.create_task(_fallback())

    async def speak(text: str, *, interruptible: bool | None = None, kind: str = "reply") -> None:
        nonlocal last_spoken, last_spoken_kind
        cancel_silence()
        payload: dict[str, Any] = {"type": "text", "token": text, "last": True}
        if interruptible is not None:
            payload["interruptible"] = interruptible
        await websocket.send_text(json.dumps(payload))
        last_spoken = text
        last_spoken_kind = kind
        logger.info("reply call_sid=%s kind=%s text=%r", call_sid, kind, text)
        log = call_logs.get(call_sid)
        if log is not None:
            log.sidecar(text)
        schedule_fallback_silence(text)

    async def speak_canned(text: str, *, interruptible: bool | None = None, kind: str = "reply") -> None:
        session = hub.get(call_sid)
        if session is not None:
            text = for_company(text, session.agent.goal.company, session.agent.goal.short)
        await speak(text, interruptible=interruptible, kind=kind)
        llm.remember_spoken(call_sid, text)

    async def replay_unheard_result(heard: str) -> None:
        nonlocal result_replayed, playing_result
        if result_replayed or not playing_result or time.monotonic() > result_until:
            return
        result, playing_result = playing_result, ""
        heard_text = (heard or "").strip()
        if heard_text and not result.lower().startswith(heard_text.lower()[:12]):
            return
        session = hub.get(call_sid)
        reference = session.agent.result_reference if session is not None else ""
        if reference:
            heard_digits = re.sub(r"\D", "", heard_text)
            if heard_digits.endswith(reference):
                return
        elif len(heard_text) >= len(result) - 12:
            return
        result_replayed = True
        logger.info("replaying unheard result call_sid=%s", call_sid)
        await speak_canned(result, interruptible=False, kind="result")

    async def start_reply(prompt: str) -> asyncio.Task[tuple[int, str]]:
        nonlocal generation
        generation += 1
        gen_id = generation
        if not call_sid:
            raise RuntimeError("reply started before setup")
        context = _task_note(hub.get(call_sid))
        return asyncio.create_task(
            _reply_in_thread(llm, call_sid, prompt, gen_id, context)
        )

    async def start_task(goal: Goal) -> None:
        nonlocal update_waiter
        assert call_sid is not None
        if update_waiter is not None:
            update_waiter.cancel()
            update_waiter = None
        session = hub.start(call_sid, TaskAgent(goal=goal, llm=get_decider()))
        board = call_logs.get(call_sid)
        if board is not None:
            board.receipt = {}
            board.company = goal.short
        if caller_number:
            session.caller_number = caller_number
        session.stage = "dialing"
        session.spoken = TASK_CALLING_SPOKEN
        await speak_canned(TASK_START_SPOKEN)
        try:
            outbound_sid = await asyncio.to_thread(place_gym_call, settings, call_sid, settings.company_number(goal.id))
        except Exception:
            logger.exception("gym dial failed call_sid=%s", call_sid)
            session.stage = "failed"
            session.spoken = TASK_DIAL_FAILED
            session.finished = True
            await speak_canned(TASK_DIAL_FAILED)
            return
        hub.bind_outbound(call_sid, outbound_sid)
        log = call_logs.get(call_sid)
        if log is not None:
            log.mark_gym_call(goal.short)
        asyncio.create_task(_watch_task_timeouts(call_sid, outbound_sid, session.attempt))

    async def wait_for_goodbye(queued_behind: bool, goodbye: str = CALLER_GOODBYE) -> bool:
        """Wait until the goodbye has been spoken. False if the caller already left."""
        estimate = _speech_seconds(goodbye) + GOODBYE_MARGIN_SECONDS
        if not saw_speaker_events or queued_behind:
            await asyncio.sleep(estimate + (GOODBYE_MAX_EXTRA_SECONDS if queued_behind else 0))
            return not reader_task.done()
        give_up = time.monotonic() + estimate + GOODBYE_MAX_EXTRA_SECONDS
        started = False
        while (remaining := give_up - time.monotonic()) > 0:
            try:
                raw = await asyncio.wait_for(incoming.get(), timeout=remaining)
            except asyncio.TimeoutError:
                return True
            if raw is None:
                return False
            try:
                event = _speaker_event(json.loads(raw))
            except (ValueError, AttributeError, TypeError):
                continue
            if event is None or event[0] != "agentSpeaking":
                continue
            if event[1]:
                started = True
            elif started:
                await asyncio.sleep(GOODBYE_TAIL_SECONDS)
                return not reader_task.done()
        return True

    async def handle_prompt(prompt: str) -> None:
        nonlocal inflight, awaiting_cancel_confirm, offered_goal, silence_prompts, answer_flush, ending_call, answering_for
        nonlocal playing_result, chat_prompt, chat_prompt_at
        if not call_sid:
            return
        playing_result = ""
        silence_prompts = 0
        cancel_silence()
        task = hub.get(call_sid)
        log = call_logs.get(call_sid)
        requested = requested_task(prompt)
        earlier, chat_prompt = chat_prompt, ""
        if (
            earlier
            and not requested
            and not (task and task.active)
            and time.monotonic() - chat_prompt_at < REQUEST_JOIN_SECONDS
            and (chat_unanswered or not earlier.endswith((".", "?", "!")))
        ):
            joined = f"{earlier.rstrip(' .,')} {prompt}"
            requested = requested_task(joined)
            if requested:
                logger.info("joined a split request call_sid=%s text=%r", call_sid, joined)
        start_cancel = bool(requested) or (awaiting_cancel_confirm and wants_yes(prompt))
        current = task.agent.goal if task else GYM_CANCEL
        goal = GOALS[requested] if requested else offered_goal if start_cancel else current
        offered_retry = last_spoken in {
            for_company(line, current.company, current.short)
            for line in (TASK_FAILED_SPOKEN, TASK_DROPPED_SPOKEN, TASK_TIMEOUT_SPOKEN, TASK_DIAL_FAILED, TASK_ALREADY_FAILED)
        }
        retry_failed = bool(
            task
            and task.stage == "failed"
            and (wants_recheck(prompt) or requested or (offered_retry and wants_retry(prompt)))
        )
        question = open_question()
        stopping = wants_stop_task(prompt, answering=bool(question))
        ending = not (task and task.active) and wants_end_call(prompt)
        if log is not None and prompt:
            log.you(prompt)
            if start_cancel:
                log.heard_cancel = True
            if wants_status(prompt):
                log.heard_status = True
            if stopping and not ending:
                log.heard_stop = True
            if wants_recheck(prompt):
                log.heard_recheck = True
        if ending:
            logger.info("caller asked to end the call call_sid=%s", call_sid)
            ending_call = True
            queued_behind = agent_speaking
            await speak_canned(CALLER_GOODBYE, interruptible=False)
            # Conversation Relay's end message cuts off speech that is still playing.
            if not await wait_for_goodbye(queued_behind):
                return
            try:
                await websocket.send_text(json.dumps({"type": "end"}))
            except Exception:
                logger.exception("could not end the call call_sid=%s", call_sid)
            return
        if task and stopping:
            if task.active:
                task.stage = "stopped"
                task.spoken = TASK_STOPPED
                task.finished = True
                task.pending_question = ""
                await asyncio.to_thread(hangup_call, settings, task.outbound_sid)
                if log is not None:
                    log.gym_stopped = True
                    log.action("Hung up the gym call.")
                await speak_canned(TASK_STOPPED)
                return
            if task.stage == "done" or task.cancellation_complete:
                await speak_canned(_already_done_line(task))
                return
            if task.stage == "stopped":
                await speak_canned(TASK_ALREADY_STOPPED)
                return
            if task.stage == "failed":
                await speak_canned(TASK_ALREADY_FAILED)
                return
        if task and question and task.agent.replaced_questions > task.spoken_replacements:
            logger.info("ignored words spoken before the new question call_sid=%s", call_sid)
            return
        if task and question:
            if wants_status(prompt):
                await speak_canned(f"{TASK_QUESTION_WAITING} {question}", kind="question")
                return
            if wants_repeat(prompt) and not answer_parts:
                await speak_canned(question, kind="question")
                return
            if answer_parts or is_answer(
                question,
                prompt,
                offer=task.agent.is_offer_question(question),
                chosen=task.agent.answers_clearly(question, prompt),
            ):
                if answer_parts and answering_for != task.agent.replaced_questions:
                    answer_parts.clear()
                answering_for = task.agent.replaced_questions
                answer_parts.append(prompt)
                if answer_flush is not None:
                    answer_flush.cancel()
                answer_flush = asyncio.create_task(relay_answer_after_pause())
                return
        if task and wants_status(prompt):
            await speak_canned(task.spoken)
            return
        if task and task.stage == "done" and not start_cancel and wants_result_again(prompt):
            await speak_canned(task.spoken)
            return
        if task and task.active and wants_keep_task(prompt):
            keep_spoken = TASK_KEEP_HOLDING if task.stage == "holding" else TASK_KEEP_GOING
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
                and current.id == goal.id
                and not wants_recheck(prompt)
                and not retry_failed
            ):
                await speak_canned(_already_done_line(task))
                return
            if not settings.task_calling_configured or not settings.company_number(goal.id):
                line = for_company(TASK_NOT_CONFIGURED, goal.company, goal.short)
                await speak(line)
                llm.remember_spoken(call_sid, line)
                return
            await start_task(goal)
            return
        if awaiting_cancel_confirm and not wants_yes(prompt):
            awaiting_cancel_confirm = False
        if not (task and task.active):
            if wants_gym_cancel(prompt) and wants_pharmacy_refill(prompt):
                await speak_canned(TASK_WHICH)
                return
            mentioned = mentioned_task(prompt)
            if mentioned and task and task.cancellation_complete and mentioned == current.id:
                await speak_canned(_already_done_line(task))
                return
            if mentioned:
                awaiting_cancel_confirm = True
                offered_goal = GOALS[mentioned]
                await speak_canned(offered_goal.ask)
                return
        chat_prompt, chat_prompt_at = prompt, time.monotonic()
        inflight = await start_reply(prompt)

    def apply_handled(handled: _Handled) -> None:
        nonlocal call_sid, pending_prompt, interrupted_before_reply
        nonlocal connection_id, agent_speaking, client_speaking
        nonlocal saw_speaker_events, silence_prompts, caller_number
        call_sid = handled.call_sid
        pending_prompt = handled.pending_prompt
        interrupted_before_reply = handled.interrupted_before_reply
        if handled.setup and call_sid:
            connection_id = _claim_connection(
                caller_generation,
                pending_caller_cleanup,
                call_sid,
            )
            limits.connected(call_sid)
            if handled.caller_number:
                caller_number = handled.caller_number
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
        nonlocal silence_prompts, ending_call, silence_task, reasked_question
        silence_task = None
        if ending_call or agent_speaking or client_speaking:
            return False
        question = open_question()
        if question:
            if question == reasked_question:
                return False
            reasked_question = question
            logger.info("re-asking the gym's question call_sid=%s", call_sid)
            await speak_canned(f"{TASK_QUESTION_REASK} {question}", kind="question")
            return False
        if gym_is_active():
            return False
        if silence_prompts == 0:
            silence_prompts = 1
            logger.info("silence re-prompt call_sid=%s", call_sid)
            task = hub.get(call_sid)
            prompt = SILENCE_PROMPT
            if task is not None and task.stage == "done":
                prompt = SILENCE_AFTER_RESULT
            elif task is not None:
                prompt = SILENCE_AFTER_TASK
            await speak_canned(prompt)
            return False
        logger.info("silence hangup call_sid=%s", call_sid)
        ending_call = True
        await speak_canned(SILENCE_GOODBYE, interruptible=False)
        if not await wait_for_goodbye(False, SILENCE_GOODBYE):
            return True
        try:
            await websocket.send_text(json.dumps({"type": "end"}))
        except Exception:
            logger.exception("could not end silent call call_sid=%s", call_sid)
        return True

    async def speak_update(update: Update) -> None:
        nonlocal answer_flush, playing_result, result_until, result_replayed
        session = hub.get(call_sid)
        if update.kind == "question" and session is not None and session.agent.replaced_questions > session.spoken_replacements:
            if answer_flush is not None:
                answer_flush.cancel()
                answer_flush = None
            answer_parts.clear()
            goal = session.agent.goal
            if update.text == for_company(session.pending_question, goal.company, goal.short):
                session.spoken_replacements = session.agent.replaced_questions
        if update.kind == "result":
            if session is not None and session.result_announced:
                return
            if session is not None:
                session.result_announced = True
        interruptible = False if update.kind == "result" else None
        await speak_canned(update.text, interruptible=interruptible, kind=update.kind)
        if update.kind == "result":
            playing_result = last_spoken
            result_until = time.monotonic() + _speech_seconds(last_spoken) + RESULT_REPLAY_MARGIN_SECONDS
            result_replayed = False
        if update.kind == "question":
            log = call_logs.get(call_sid)
            if log is not None:
                log.asked += 1
            arm_silence()
        elif not gym_is_active():
            arm_silence()

    try:
        while True:
            if ending_call:
                break
            if inflight is None and not pending_prompt:
                waiters: set[asyncio.Task[Any]] = {asyncio.create_task(incoming.get())}
                getter = next(iter(waiters))
                session = hub.get(call_sid)
                if session is not None and update_waiter is None:
                    update_waiter = asyncio.create_task(session.updates.get())
                if update_waiter is not None:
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
                    elif update_waiter is not None and update_waiter in done:
                        held_update = update_waiter.result()
                        update_waiter = None
                        session = hub.get(call_sid)
                        if session is not None:
                            session.updates.put_nowait(held_update)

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

                if update_waiter is not None and update_waiter in done:
                    update = update_waiter.result()
                    update_waiter = None
                    await speak_update(update)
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
            busy: set[asyncio.Task[Any]] = {getter}
            if inflight is not None:
                busy.add(inflight)
            session = hub.get(call_sid)
            if session is not None and update_waiter is None:
                update_waiter = asyncio.create_task(session.updates.get())
            if update_waiter is not None:
                busy.add(update_waiter)
            done, _unfinished = await asyncio.wait(busy, return_when=asyncio.FIRST_COMPLETED)

            if update_waiter is not None and update_waiter in done:
                update = update_waiter.result()
                update_waiter = None
                await speak_update(update)
                if update.kind != "progress":
                    # The chat reply was written before this update, so it is out of date.
                    generation += 1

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
                if pending_prompt and gym_is_active() and wants_stop_task(pending_prompt, answering=bool(open_question())):
                    urgent, pending_prompt = pending_prompt, ""
                    generation += 1
                    await handle_prompt(urgent)
            else:
                getter.cancel()
                try:
                    await getter
                except asyncio.CancelledError:
                    pass

            if update_waiter is not None and inflight is not None and inflight in done:
                update_waiter.cancel()
                try:
                    held_update = await update_waiter
                except asyncio.CancelledError:
                    held_update = None
                update_waiter = None
                session = hub.get(call_sid)
                if held_update is not None and session is not None:
                    session.updates.put_nowait(held_update)

            if inflight is not None and inflight in done:
                gen_id, reply = inflight.result()
                inflight = None
                stale = (
                    gen_id != generation
                    or bool(pending_prompt)
                    or interrupted_before_reply
                )
                chat_unanswered = stale
                if stale:
                    llm.mark_unspoken(call_sid)
                    logger.info(
                        "dropped stale reply call_sid=%s generation=%s",
                        call_sid,
                        gen_id,
                    )
                else:
                    task = hub.get(call_sid)
                    if task and task.active and claims_live_task_stopped(reply):
                        logger.warning("blocked false stop claim call_sid=%s text=%r", call_sid, reply)
                        reply = for_company(TASK_STILL_RUNNING, task.agent.goal.company, task.agent.goal.short)
                        llm.replace_last_spoken(call_sid, reply)
                    elif (
                        task
                        and task.active
                        and not task.agent.person_seen
                        and claims_live_person(reply)
                    ):
                        logger.warning("blocked invented gym person call_sid=%s text=%r", call_sid, reply)
                        reply = TASK_KEEP_HOLDING if task.stage == "holding" else TASK_STILL_RUNNING
                        reply = for_company(reply, task.agent.goal.company, task.agent.goal.short)
                        llm.replace_last_spoken(call_sid, reply)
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
        if answer_flush is not None:
            answer_flush.cancel()
        if update_waiter is not None:
            update_waiter.cancel()
        if inflight is not None:
            try:
                await inflight
            except Exception:
                logger.exception("in-flight reply failed during hangup call_sid=%s", call_sid)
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
            logger.info("waiting for caller reconnect call_sid=%s close_code=%s", call_sid, close_code)
        else:
            await _finish_caller_session(call_sid, llm)
        logger.info("websocket closed call_sid=%s", call_sid)


# ---------------------------------------------------------------- company call


def _stage_for(decision: Decision, session: TaskSession) -> str:
    if session.agent.person_seen:
        return "talking"
    if decision.company_state == "hold" or session.agent.held:
        return "holding"
    return "menu"


@app.websocket("/ws/task")
async def task_websocket(websocket: WebSocket) -> None:
    """Company-side Conversation Relay: hear the company, decide, and act."""
    if not websocket_allowed(settings, websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    user_call_sid: str | None = None
    outbound_sid: str | None = None
    connection_id = 0
    close_code: int | None = None
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    heard_buffer: list[tuple[float, str]] = []
    settle: asyncio.Task[None] | None = None
    settle_wait = 0.0
    answer_waiter: asyncio.Task[str] | None = None
    silence: asyncio.Task[None] | None = None
    received_at: dict[int, float] = {}
    last_press_at = 0.0
    company_heard_at = 0.0
    unfinished_since = 0.0
    speaking_until = 0.0
    relay_until = 0.0

    async def reader() -> None:
        nonlocal close_code, company_heard_at, unfinished_since
        try:
            while True:
                raw_message = await websocket.receive_text()
                now = time.monotonic()
                received_at[id(raw_message)] = now
                if '"prompt"' in raw_message:
                    company_heard_at = now
                    unfinished_since = now if _is_partial_prompt(raw_message) else 0.0
                await incoming.put(raw_message)
        except WebSocketDisconnect as exc:
            close_code = exc.code
            await incoming.put(None)
        except Exception:
            logger.exception("task websocket reader failed user_call_sid=%s", user_call_sid)
            await incoming.put(None)

    reader_task = asyncio.create_task(reader())

    def company_mid_utterance() -> bool:
        """Speech-to-text still holds words from the company that it has not finalised."""
        return bool(unfinished_since) and time.monotonic() - unfinished_since < UNFINISHED_SPEECH_SECONDS

    async def wait_for_company_quiet() -> None:
        """Do not start talking while the company is still mid-sentence."""
        give_up = time.monotonic() + COMPANY_QUIET_MAX_WAIT_SECONDS
        while time.monotonic() < give_up:
            quiet_for = time.monotonic() - company_heard_at
            if quiet_for >= COMPANY_QUIET_SECONDS and not company_mid_utterance():
                return
            await asyncio.sleep(max(0.1, COMPANY_QUIET_SECONDS - quiet_for))

    async def say_to_company(text: str) -> None:
        nonlocal speaking_until
        await wait_for_company_quiet()
        session = hub.get(user_call_sid)
        if session is None or session.stage == "stopped":
            return
        await websocket.send_text(json.dumps({"type": "text", "token": text, "last": True}))
        speaking_until = max(speaking_until, time.monotonic()) + _speech_seconds(text)
        log = call_logs.get(user_call_sid)
        if log is not None:
            log.sidecar_to_gym(text)
        logger.info("said to gym user_call_sid=%s text=%r", user_call_sid, text)

    async def execute(session: TaskSession, decision: Decision) -> bool:
        nonlocal last_press_at
        log = call_logs.get(user_call_sid)
        logger.info(
            "agent decision user_call_sid=%s action=%s source=%s state=%s note=%r guard=%r",
            user_call_sid,
            decision.action,
            decision.source,
            decision.company_state,
            decision.note,
            decision.guard,
        )
        if log is not None:
            log.decision(decision)
        if not session.active:
            return True
        if decision.action == "press":
            last_press_at = time.monotonic()
            await websocket.send_text(json.dumps({"type": "sendDigits", "digits": decision.digits}))
            if log is not None:
                log.sidecar_to_gym(f"Pressed {decision.digits}.")
        elif decision.action == "say":
            await say_to_company(decision.say)
        elif decision.action == "ask_user":
            if session.agent.person_seen and decision.tell_company_to_hold:
                await say_to_company(HOLD_LINE_TO_COMPANY)
            if not session.active:
                return True
            hub.ask(session, decision.question)
            return False
        elif decision.action == "done":
            session.result_line = session.agent.result_line()
            hub.note(session, "done", session.result_line, kind="result")
            if log is not None:
                log.gym_finished = True
                log.outcome = session.agent.result_outcome
                reference = session.agent.result_reference
                record = crm.was_issued(reference) if reference else None
                if record:
                    log.action(f"Reference {reference} matches the gym's own record.")
                elif reference:
                    logger.warning("heard reference %s was not issued by the gym user_call_sid=%s", reference, user_call_sid)
                    log.action(f"Reference {reference} does NOT match the gym's own record.")
                else:
                    log.action("No reference was heard.")
            asyncio.create_task(_send_receipt(session))
            if decision.say:
                await say_to_company(decision.say)
                await asyncio.sleep(_speech_seconds(decision.say))
            await websocket.send_text(json.dumps({"type": "end"}))
            return True
        elif decision.action == "fail":
            hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
            if log is not None:
                log.gym_failed = True
            await websocket.send_text(json.dumps({"type": "end"}))
            return True

        if not session.active:
            return True
        stage = _stage_for(decision, session)
        if decision.caller_update:
            hub.note(session, stage, decision.caller_update)
        else:
            session.stage = stage
        return False

    def arm_silence(session: TaskSession, current: asyncio.Task[None] | None) -> asyncio.Task[None] | None:
        """After a person answers, notice when the company goes quiet on us."""
        if current is not None:
            current.cancel()
        agent = session.agent
        if not agent.person_seen or agent.finished:
            return None
        if agent.awaiting_question and not agent.offer_overtakes_question():
            return None
        wait = max(0.0, speaking_until - time.monotonic()) + COMPANY_SILENCE_SECONDS
        return asyncio.create_task(asyncio.sleep(wait))

    try:
        while True:
            getter = asyncio.create_task(incoming.get())
            waiters: set[asyncio.Task[Any]] = {getter}
            session = hub.get(user_call_sid)
            if session is not None and answer_waiter is None:
                answer_waiter = asyncio.create_task(session.answers.get())
            if answer_waiter is not None:
                waiters.add(answer_waiter)
            if settle is not None:
                waiters.add(settle)
            if silence is not None:
                waiters.add(silence)
            done, _unfinished = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)

            if getter in done:
                raw = getter.result()
                if raw is None:
                    break
                arrived = received_at.pop(id(raw), time.monotonic())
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
                        connection_id = _claim_connection(task_generation, pending_task_cleanup, user_call_sid)
                    if outbound_sid and not session.outbound_sid:
                        hub.bind_outbound(session.user_call_sid, outbound_sid)
                    if not reconnect and session.stage in {"starting", "dialing"}:
                        session.stage = "calling"
                        session.spoken = TASK_CALLING_SPOKEN
                elif msg_type == "prompt":
                    if silence is not None:
                        silence.cancel()
                        silence = None
                    if message.get("last") is False:
                        # The company is still talking: hold the turn open, but not forever.
                        if settle is not None and heard_buffer and arrived - heard_buffer[0][0] < MAX_TURN_SECONDS:
                            settle.cancel()
                            settle = asyncio.create_task(asyncio.sleep(settle_wait))
                        continue
                    heard = str(message.get("voicePrompt", "") or "").strip()
                    logger.info("task prompt user_call_sid=%s text=%r", user_call_sid, heard)
                    log = call_logs.get(user_call_sid)
                    if log is not None and heard:
                        log.gym(heard)
                    session = hub.get(user_call_sid)
                    if not heard or session is None or not session.active:
                        continue
                    heard_buffer.append((arrived, heard))
                    if settle is not None:
                        settle.cancel()
                    if not session.agent.person_seen:
                        settle_wait = MENU_SETTLE_SECONDS
                    elif session.agent.company_turn_complete(" ".join(text for _t, text in heard_buffer)):
                        settle_wait = PERSON_SETTLE_SECONDS
                    else:
                        settle_wait = PERSON_MIDTURN_SETTLE_SECONDS
                    settle = asyncio.create_task(asyncio.sleep(settle_wait))
                elif msg_type == "error":
                    logger.error(
                        "task CR error user_call_sid=%s description=%s",
                        user_call_sid,
                        message.get("description"),
                    )
                else:
                    logger.info("ignored task message type=%s user_call_sid=%s", msg_type, user_call_sid)
                continue

            getter.cancel()
            try:
                await getter
            except asyncio.CancelledError:
                pass

            session = hub.get(user_call_sid)
            if settle is not None and settle in done:
                settle = None
                if company_mid_utterance() and heard_buffer and time.monotonic() - heard_buffer[0][0] < MAX_TURN_SECONDS:
                    settle = asyncio.create_task(asyncio.sleep(0.3))
                    continue
                stale = [text for arrived, text in heard_buffer if arrived < last_press_at]
                text = " ".join(text for arrived, text in heard_buffer if arrived >= last_press_at)
                last_heard_at = max((arrived for arrived, _t in heard_buffer), default=0.0)
                heard_buffer.clear()
                if session is None or not session.active:
                    continue
                if stale:
                    logger.info("company speech from before the key press user_call_sid=%s text=%r", user_call_sid, stale)
                    session.agent.on_company_before_press(" ".join(stale))
                if not text:
                    continue
                if last_heard_at <= relay_until and session.agent.on_company_during_relay(text):
                    logger.info("ignored a still-there check that crossed the client's answer user_call_sid=%s", user_call_sid)
                    silence = arm_silence(session, silence)
                    continue
                decision = await asyncio.to_thread(session.agent.on_company, text)
                if await execute(session, decision):
                    break
                silence = arm_silence(session, silence)
                continue

            if answer_waiter is not None and answer_waiter in done:
                answer = answer_waiter.result()
                answer_waiter = None
                if session is None or not session.active:
                    continue
                if session.answered_for != session.agent.replaced_questions:
                    logger.info("dropped an answer to a replaced question user_call_sid=%s", user_call_sid)
                    continue
                decision = await asyncio.to_thread(session.agent.on_answer, answer)
                if await execute(session, decision):
                    break
                if decision.action == "say":
                    relay_until = speaking_until + RELAY_OVERLAP_SECONDS
                silence = arm_silence(session, silence)
                continue

            if silence is not None and silence in done:
                silence = None
                if session is None or not session.active or heard_buffer:
                    continue
                decision = session.agent.on_company_silence()
                if decision.action == "wait":
                    continue
                if await execute(session, decision):
                    break
                silence = arm_silence(session, silence)
                continue
    except Exception:
        logger.exception("task websocket error user_call_sid=%s", user_call_sid)
    finally:
        reader_task.cancel()
        if settle is not None:
            settle.cancel()
        if silence is not None:
            silence.cancel()
        if answer_waiter is not None:
            answer_waiter.cancel()
        if (
            user_call_sid
            and connection_id
            and task_generation.get(user_call_sid) not in {None, connection_id}
        ):
            logger.info("task websocket superseded user_call_sid=%s", user_call_sid)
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
            logger.info("waiting for task reconnect user_call_sid=%s close_code=%s", user_call_sid, close_code)
        else:
            await _fail_task_session(user_call_sid)
        logger.info("task websocket closed user_call_sid=%s", user_call_sid)


# ---------------------------------------------------------------- Sam, the gym representative


@app.websocket("/ws/pharmacist")
async def pharmacist_websocket(websocket: WebSocket) -> None:
    await rep_websocket(websocket)


@app.websocket("/ws/rep")
async def rep_websocket(websocket: WebSocket) -> None:
    """A mock company's scripted staff member on the company side of the call."""
    if not websocket_allowed(settings, websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    pharmacy_line = websocket.url.path == "/ws/pharmacist"
    rep = Pharmacist(crm) if pharmacy_line else GymRep(crm)
    greeting = PHARMACIST_GREETING if pharmacy_line else REP_GREETING
    call_sid: str | None = None
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    patience: asyncio.Task[None] | None = None
    settle: asyncio.Task[None] | None = None
    heard_parts: list[str] = []
    speaking_until = 0.0
    unfinished_since = 0.0
    cut_off = ""
    cut_off_until = 0.0

    async def reader() -> None:
        try:
            while True:
                await incoming.put(await websocket.receive_text())
        except WebSocketDisconnect:
            await incoming.put(None)
        except Exception:
            logger.exception("rep websocket reader failed call_sid=%s", call_sid)
            await incoming.put(None)

    reader_task = asyncio.create_task(reader())

    def arm_patience(after_text: str) -> asyncio.Task[None]:
        return asyncio.create_task(asyncio.sleep(REP_PATIENCE_SECONDS + _speech_seconds(after_text)))

    async def reply(text: str, end: bool) -> bool:
        nonlocal speaking_until
        await websocket.send_text(json.dumps({"type": "text", "token": text, "last": True}))
        speaking_until = time.monotonic() + _speech_seconds(text)
        logger.info("rep said call_sid=%s state=%s text=%r", call_sid, rep.state, text)
        if end:
            await asyncio.sleep(_speech_seconds(text))
            await websocket.send_text(json.dumps({"type": "end"}))
            return True
        return False

    try:
        while True:
            getter = asyncio.create_task(incoming.get())
            waiters: set[asyncio.Task[Any]] = {getter}
            if patience is not None:
                waiters.add(patience)
            if settle is not None:
                waiters.add(settle)
            done, _unfinished = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                raw = getter.result()
                if raw is None:
                    break
                try:
                    message = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(message, dict):
                    continue
                msg_type = message.get("type")
                if msg_type == "setup":
                    call_sid = str(message.get("callSid") or "") or None
                    logger.info("rep CR setup call_sid=%s", call_sid)
                    patience = arm_patience(greeting)
                elif msg_type == "prompt" and message.get("last") is False:
                    unfinished_since = time.monotonic()
                    if cut_off and unfinished_since < cut_off_until:
                        cut_off_until = unfinished_since + UNFINISHED_SPEECH_SECONDS
                    if settle is not None:
                        settle.cancel()
                        settle = asyncio.create_task(asyncio.sleep(max(REP_SETTLE_SECONDS, speaking_until - time.monotonic() + 0.4)))
                elif msg_type == "prompt":
                    unfinished_since = 0.0
                    heard = str(message.get("voicePrompt", "") or "").strip()
                    logger.info("rep heard call_sid=%s text=%r", call_sid, heard)
                    if not heard:
                        continue
                    if cut_off:
                        if time.monotonic() < cut_off_until:
                            heard_parts.append(cut_off)
                        cut_off = ""
                    heard_parts.append(heard)
                    if patience is not None:
                        patience.cancel()
                        patience = None
                    if settle is not None:
                        settle.cancel()
                    pause = max(REP_SETTLE_SECONDS, speaking_until - time.monotonic() + 0.4)
                    settle = asyncio.create_task(asyncio.sleep(pause))
                elif msg_type == "error":
                    logger.error("rep CR error call_sid=%s description=%s", call_sid, message.get("description"))
                continue
            getter.cancel()
            try:
                await getter
            except asyncio.CancelledError:
                pass
            if settle is not None and settle in done:
                settle = None
                if unfinished_since and time.monotonic() - unfinished_since < UNFINISHED_SPEECH_SECONDS:
                    settle = asyncio.create_task(asyncio.sleep(0.3))
                    continue
                turn = " ".join(heard_parts)
                heard_parts.clear()
                answer = rep.on_heard(turn)
                if answer is None:
                    patience = asyncio.create_task(asyncio.sleep(REP_UNCLEAR_SECONDS))
                    continue
                if await reply(answer.say, answer.end):
                    break
                patience = arm_patience(answer.say)
                continue
            if patience is not None and patience in done:
                if unfinished_since and time.monotonic() - unfinished_since < UNFINISHED_SPEECH_SECONDS:
                    patience = asyncio.create_task(asyncio.sleep(0.3))
                    continue
                fragment = " ".join(rep.turn)
                nudge = rep.on_silence()
                patience = None
                if fragment and nudge is not None and not nudge.end:
                    cut_off = fragment
                    cut_off_until = time.monotonic() + _speech_seconds(nudge.say) + RELAY_OVERLAP_SECONDS
                if nudge is None:
                    continue
                if await reply(nudge.say, nudge.end):
                    break
                patience = arm_patience(nudge.say)
    except Exception:
        logger.exception("rep websocket error call_sid=%s", call_sid)
    finally:
        reader_task.cancel()
        if patience is not None:
            patience.cancel()
        if settle is not None:
            settle.cancel()
        logger.info(
            "rep websocket closed call_sid=%s state=%s outcome=%s",
            call_sid,
            rep.state,
            rep.outcome,
        )


# ---------------------------------------------------------------- timers and helpers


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
        hub.note(session, "failed", TASK_TIMEOUT_SPOKEN, kind="failed")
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
        hub.note(session, "failed", TASK_TIMEOUT_SPOKEN, kind="failed")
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
    try:
        reply = await asyncio.wait_for(asyncio.to_thread(llm.reply, call_sid, prompt, context), CALLER_REPLY_SECONDS)
    except asyncio.TimeoutError:
        logger.warning("caller reply took too long call_sid=%s", call_sid)
        reply = FALLBACK_SPOKEN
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
        caller_number: str = "",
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
        self.caller_number = caller_number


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
            logger.warning("setup without callSid")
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
            caller_number=str(message.get("from") or "").strip(),
        )

    if speaker_event is not None:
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


@app.get("/dashboard")
async def dashboard_page() -> Response:
    return dashboard.page()


@app.get("/dashboard/state")
async def dashboard_state(request: Request) -> Response:
    return dashboard.state(request.headers.get("authorization", ""), call_logs, hub)


@app.get("/")
async def root() -> PlainTextResponse:
    return PlainTextResponse(
        "Sidecar Phase 4C is running. POST /twiml for the caller. "
        "POST /ivr for the mock gym. POST /pharmacy for the mock pharmacy. GET /health for status.\n"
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
    logger.info("Agent model: %s", settings.agent_model if settings.agent_use_gemini else "rules only")
    link_file = dashboard.save_link(settings.port, settings.public_host)
    logger.info("Private dashboard link saved in %s", link_file)
    logging.getLogger("uvicorn.access").addFilter(QuietPolling())
    uvicorn.run(app, host="0.0.0.0", port=settings.port, reload=False)
