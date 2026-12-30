"""The caller line while the chat model is still thinking."""

from __future__ import annotations

import asyncio
import json
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from fastapi import WebSocketDisconnect

import app.main as server
from app.call_log import CallLogBook
from app.line_emulator import FakeChat
from app.prompts import FALLBACK_SPOKEN, TASK_FAILED_SPOKEN, TASK_STOPPED


class FakeSocket:
    def __init__(self) -> None:
        self.inbox: asyncio.Queue[str | None] = asyncio.Queue()
        self.sent: list[dict] = []

    async def accept(self) -> None:
        return None

    async def close(self, code: int = 1000) -> None:
        return None

    async def receive_text(self) -> str:
        raw = await self.inbox.get()
        if raw is None:
            raise WebSocketDisconnect(code=1000)
        return raw

    async def send_text(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    def push(self, **message: object) -> None:
        self.inbox.put_nowait(json.dumps(message))

    def say(self, text: str) -> None:
        self.push(type="prompt", voicePrompt=text, last=True)

    def spoken(self) -> list[str]:
        return [m["token"] for m in self.sent if m.get("type") == "text"]

    async def wait_for(self, text: str, timeout: float = 3.0) -> None:
        give_up = time.monotonic() + timeout
        while text not in self.spoken():
            if time.monotonic() > give_up:
                raise AssertionError(f"never heard {text!r}; heard {self.spoken()!r}")
            await asyncio.sleep(0.02)


class SlowChat(FakeChat):
    def __init__(self) -> None:
        self.release = threading.Event()

    def reply(self, call_sid: str, user_text: str, context: str = "") -> str:
        self.release.wait(5)
        return "Slow chat reply."


class CallerLoopTests(unittest.TestCase):
    def run_call(self, body) -> None:
        async def flow() -> None:
            chat = SlowChat()
            with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                server,
                sessions=chat,
                call_logs=CallLogBook(Path(tmp)),
                websocket_allowed=lambda *_: True,
                hangup_call=lambda *_: None,
                place_gym_call=lambda *_: "CAnew",
                get_decider=lambda: None,
                settings=replace(
                    server.settings,
                    public_host="example.test",
                    twilio_account_sid="ACtest",
                    twilio_auth_token="test",
                    twilio_from_number="+15555550100",
                    mock_ivr_number="+15555550101",
                ),
            ):
                socket = FakeSocket()
                task = asyncio.create_task(server.websocket_endpoint(socket))
                socket.push(type="setup", callSid="CAloop", **{"from": "+447700900000"})
                await asyncio.sleep(0.05)
                try:
                    await body(socket, chat)
                finally:
                    chat.release.set()
                    socket.inbox.put_nowait(None)
                    await asyncio.wait_for(task, 5)

        asyncio.run(flow())

    def live_session(self):
        session = server.hub.start("CAloop")
        server.hub.bind_outbound("CAloop", "CAout")
        session.stage = "holding"
        return session

    def test_updates_and_stop_work_while_chat_thinks(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            session = self.live_session()
            socket.say("Tell me something.")
            await asyncio.sleep(0.1)
            server.hub.note(session, "holding", "Still holding.")
            await socket.wait_for("Still holding.")
            socket.say("Stop the gym call.")
            await socket.wait_for(TASK_STOPPED)
            chat.release.set()
            await asyncio.sleep(0.2)
            self.assertNotIn("Slow chat reply.", socket.spoken())

        self.run_call(body)

    def test_slow_chat_falls_back(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            socket.say("Tell me something.")
            await socket.wait_for(FALLBACK_SPOKEN)

        with mock.patch.object(server, "CALLER_REPLY_SECONDS", 0.2):
            self.run_call(body)

    def test_retry_only_right_after_the_failure(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            session = self.live_session()
            server.hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
            socket.push(type="info", name="clientSpeaking", value="off")
            await socket.wait_for(TASK_FAILED_SPOKEN)
            socket.say("What else can you do?")
            await socket.wait_for("Slow chat reply.")
            socket.say("Yes.")
            await asyncio.sleep(0.2)
            self.assertIs(server.hub.get("CAloop"), session)

        self.run_call(body)

    def test_clear_yes_after_failure_retries(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            session = self.live_session()
            server.hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
            socket.push(type="info", name="clientSpeaking", value="off")
            await socket.wait_for(TASK_FAILED_SPOKEN)
            socket.say("Yes please.")
            await asyncio.sleep(0.3)
            self.assertIsNot(server.hub.get("CAloop"), session)

        self.run_call(body)


if __name__ == "__main__":
    unittest.main()
