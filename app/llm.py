"""Gemini chat sessions for Sidecar."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import errors, types

from app.prompts import (
    EMPTY_PROMPT_SPOKEN,
    FALLBACK_SPOKEN,
    SYSTEM_PROMPT,
    UNHEARD_REPLY,
    UNSPOKEN_REPLY,
)
from app.speech import normalize_spoken

logger = logging.getLogger("sidecar.llm")

_TRANSIENT_CODES = {408, 429, 500, 502, 503, 504, 529}
_RETRY_DELAY_SECONDS = 0.7


@dataclass
class _CallSession:
    chat: Any
    model: str
    last_reply_in_history: bool = False
    using_fallback: bool = False


class GeminiSessions:
    """Per-call Gemini chat sessions."""

    def __init__(self, api_key: str, model: str, fallback_model: str) -> None:
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=10000))
        self._model = model
        self._fallback_model = fallback_model
        self._sessions: dict[str, _CallSession] = {}

    def start(self, call_sid: str, *, reconnect: bool = False) -> None:
        if call_sid in self._sessions:
            logger.info(
                "Kept Gemini session call_sid=%s reconnect=%s",
                call_sid,
                reconnect,
            )
            return
        self._sessions[call_sid] = _CallSession(
            chat=self._new_chat(self._model),
            model=self._model,
        )
        logger.info("Started Gemini session for call %s model=%s", call_sid, self._model)

    def end(self, call_sid: str | None) -> None:
        if call_sid and call_sid in self._sessions:
            self._sessions.pop(call_sid, None)
            logger.info("Cleared Gemini session for call %s", call_sid)

    def reply(self, call_sid: str, user_text: str, context: str = "") -> str:
        state = self._sessions.get(call_sid)
        if state is None:
            logger.error("No session for call %s", call_sid)
            return FALLBACK_SPOKEN

        text = (user_text or "").strip()
        if not text:
            state.last_reply_in_history = False
            return EMPTY_PROMPT_SPOKEN

        model_input = text
        if context.strip():
            model_input = f"{text}\n\nSidecar task note: {context.strip()}"

        try:
            return self._speak(call_sid, model_input)
        except Exception as first_error:
            if not _should_retry(first_error):
                logger.exception("Gemini reply failed for call %s", call_sid)
                state.last_reply_in_history = False
                return FALLBACK_SPOKEN

            logger.warning(
                "Gemini transient failure call_sid=%s model=%s error=%s; retrying once",
                call_sid,
                state.model,
                first_error,
            )
            time.sleep(_RETRY_DELAY_SECONDS)
            try:
                return self._speak(call_sid, model_input)
            except Exception as retry_error:
                if not self._can_fall_back(state) or not _should_retry(retry_error):
                    logger.exception("Gemini retry failed for call %s", call_sid)
                    state.last_reply_in_history = False
                    return FALLBACK_SPOKEN

                logger.warning(
                    "Gemini retry failed call_sid=%s model=%s; falling back to %s",
                    call_sid,
                    state.model,
                    self._fallback_model,
                )
                try:
                    self._switch_to_fallback(call_sid)
                    return self._speak(call_sid, model_input)
                except Exception:
                    logger.exception("Gemini fallback failed for call %s", call_sid)
                    state.last_reply_in_history = False
                    return FALLBACK_SPOKEN

    def remember_spoken(self, call_sid: str | None, spoken: str) -> None:
        """Keep canned Sidecar lines in Gemini history."""
        if not call_sid or not spoken.strip():
            return
        state = self._sessions.get(call_sid)
        if state is None:
            return
        history = _history_snapshot(state.chat)
        history.append(
            types.Content(
                role="user",
                parts=[types.Part(text="Sidecar spoke a task update to the caller.")],
            )
        )
        history.append(
            types.Content(role="model", parts=[types.Part(text=spoken.strip())])
        )
        state.chat = self._new_chat(state.model, history)
        state.last_reply_in_history = True

    def note_interrupt(self, call_sid: str | None, heard: str) -> None:
        """Keep only the words the caller actually heard."""
        if not call_sid:
            return
        state = self._sessions.get(call_sid)
        if state is None or not state.last_reply_in_history:
            return
        spoken_portion = (heard or "").strip() or UNHEARD_REPLY
        self._replace_last_model_text(call_sid, spoken_portion)
        logger.info(
            "trimmed interrupted reply call_sid=%s heard=%r",
            call_sid,
            spoken_portion,
        )

    def replace_last_spoken(self, call_sid: str | None, spoken: str) -> None:
        """Replace a finished reply that Sidecar will not speak."""
        if not call_sid or not spoken.strip():
            return
        self._replace_last_model_text(call_sid, spoken.strip())
        state = self._sessions.get(call_sid)
        if state is not None:
            state.last_reply_in_history = True

    def mark_unspoken(self, call_sid: str | None) -> None:
        """Drop a reply that finished after the caller had already moved on."""
        if not call_sid:
            return
        state = self._sessions.get(call_sid)
        if state is None or not state.last_reply_in_history:
            return
        self._replace_last_model_text(call_sid, UNSPOKEN_REPLY)
        logger.info("marked reply unspoken call_sid=%s", call_sid)

    def _speak(self, call_sid: str, text: str) -> str:
        state = self._sessions[call_sid]
        response = state.chat.send_message(text)
        raw = (response.text or "").strip()
        spoken = normalize_spoken(raw) or FALLBACK_SPOKEN
        self._replace_last_model_text(call_sid, spoken)
        state = self._sessions[call_sid]
        state.last_reply_in_history = True
        return spoken

    def _can_fall_back(self, state: _CallSession) -> bool:
        return (
            not state.using_fallback
            and bool(self._fallback_model)
            and self._fallback_model != state.model
        )

    def _switch_to_fallback(self, call_sid: str) -> None:
        state = self._sessions[call_sid]
        history = _history_snapshot(state.chat)
        state.chat = self._new_chat(self._fallback_model, history)
        state.model = self._fallback_model
        state.using_fallback = True
        logger.info(
            "Switched call %s to fallback model %s",
            call_sid,
            self._fallback_model,
        )

    def _new_chat(
        self,
        model: str,
        history: list[types.Content] | None = None,
    ) -> Any:
        return self._client.chats.create(
            model=model,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
            history=history,
        )

    def _replace_last_model_text(self, call_sid: str, text: str) -> None:
        state = self._sessions.get(call_sid)
        if state is None:
            return
        history = _history_snapshot(state.chat)
        if not history or history[-1].role != "model":
            return
        history[-1] = types.Content(role="model", parts=[types.Part(text=text)])
        state.chat = self._new_chat(state.model, history)


def _should_retry(exc: Exception) -> bool:
    if isinstance(exc, errors.APIError) and exc.code in _TRANSIENT_CODES:
        return True
    return isinstance(exc, (TimeoutError, ConnectionError)) or "timeout" in type(exc).__name__.lower()


def _history_snapshot(chat: Any) -> list[types.Content]:
    copied: list[types.Content] = []
    for item in chat.get_history(curated=True):
        parts = [
            types.Part(text=part.text)
            for part in (item.parts or [])
            if getattr(part, "text", None)
        ]
        copied.append(types.Content(role=item.role, parts=parts))
    return copied
