"""Sidecar Phase 1 — inbound Conversation Relay hello path."""

from __future__ import annotations

import asyncio
import json
import logging
import xml.sax.saxutils as xml_escape
from typing import Any

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, Response

from app.config import load_settings
from app.llm import GeminiSessions
from app.prompts import WELCOME_GREETING

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sidecar")

settings = load_settings()
app = FastAPI(title="Sidecar", version="0.1.0")
sessions: GeminiSessions | None = None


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


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "sidecar",
        "phase": 1,
        "public_host_configured": bool(settings.public_host),
        "gemini_configured": bool(settings.google_api_key),
        "model": settings.gemini_model,
        "fallback_model": settings.gemini_fallback_model,
    }


@app.post("/twiml")
async def twiml_endpoint() -> Response:
    """Return TwiML that connects the call to Conversation Relay."""
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("twiml blocked: %s", exc)
        spoken = xml_escape.escape(
            "Sidecar is not configured yet. Please check the environment settings and try again."
        )
        return Response(
            content=f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say>{spoken}</Say>
  <Hangup/>
</Response>
""",
            media_type="application/xml",
            status_code=503,
        )

    greeting = xml_escape.escape(WELCOME_GREETING, {"'": "&apos;", '"': "&quot;"})
    provider = xml_escape.escape(settings.tts_provider)
    voice = xml_escape.escape(settings.tts_voice)
    ws_url = xml_escape.escape(settings.ws_url)

    xml_response = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{ws_url}" welcomeGreeting="{greeting}" ttsProvider="{provider}" voice="{voice}" />
  </Connect>
</Response>
"""
    return Response(content=xml_response, media_type="application/xml")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Conversation Relay WebSocket: prompts in, spoken tokens out."""
    await websocket.accept()
    call_sid: str | None = None
    llm = get_sessions()
    incoming: asyncio.Queue[str | None] = asyncio.Queue()
    inflight: asyncio.Task[tuple[int, str]] | None = None
    generation = 0
    pending_prompt = ""
    interrupted_before_reply = False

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

    async def start_reply(prompt: str) -> asyncio.Task[tuple[int, str]]:
        nonlocal generation
        generation += 1
        gen_id = generation
        if not call_sid:
            raise RuntimeError("reply started before setup")
        return asyncio.create_task(_reply_in_thread(llm, call_sid, prompt, gen_id))

    try:
        while True:
            if inflight is None:
                raw = await incoming.get()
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
                if handled.prompt_to_start is not None:
                    inflight = await start_reply(handled.prompt_to_start)
                continue

            getter = asyncio.create_task(incoming.get())
            done, _unfinished = await asyncio.wait(
                {getter, inflight},
                return_when=asyncio.FIRST_COMPLETED,
            )

            # A message that arrived while Gemini was thinking wins over a
            # reply that finished in the same moment.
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

            if inflight in done:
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
                    await websocket.send_text(
                        json.dumps({"type": "text", "token": reply, "last": True})
                    )
                    logger.info("reply call_sid=%s text=%r", call_sid, reply)
                interrupted_before_reply = False
                if pending_prompt and call_sid:
                    inflight = await start_reply(pending_prompt)
                    pending_prompt = ""

    except Exception:
        logger.exception("websocket error call_sid=%s", call_sid)
    finally:
        reader_task.cancel()
        if inflight is not None:
            try:
                await inflight
            except Exception:
                logger.exception(
                    "in-flight reply failed during hangup call_sid=%s", call_sid
                )
        llm.end(call_sid)
        logger.info("websocket closed call_sid=%s", call_sid)


async def _reply_in_thread(
    llm: GeminiSessions,
    call_sid: str,
    prompt: str,
    gen_id: int,
) -> tuple[int, str]:
    reply = await asyncio.to_thread(llm.reply, call_sid, prompt)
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
        "Sidecar Phase 1 is running. POST /twiml for Twilio. GET /health for status.\n"
    )


if __name__ == "__main__":
    try:
        settings.require_runtime()
    except RuntimeError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc

    logger.info("Starting Sidecar on port %s", settings.port)
    logger.info("ConversationRelay WebSocket URL: %s", settings.ws_url)
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=False)
