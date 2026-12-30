"""Signed webhook checks: the real security path, driven through the app without a live call."""

from __future__ import annotations

import asyncio
import unittest
import urllib.parse
from unittest import mock

from twilio.request_validator import RequestValidator

import app.main as server
from app.config import Settings
from app.prompts import TASK_DROPPED_SPOKEN, TASK_FAILED_SPOKEN


def _settings() -> Settings:
    return Settings(
        google_api_key="test-key",
        public_host="example.test",
        port=8080,
        gemini_model="gemini-3.5-flash-lite",
        gemini_fallback_model="gemini-3.1-flash-lite",
        tts_provider="Google",
        tts_voice="en-US-Journey-D",
        twilio_account_sid="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        twilio_auth_token="test-auth-token",
        twilio_from_number="+15555550100",
        mock_ivr_number="+15555550101",
        validate_signatures=True,
    )


def _post(path: str, form: dict[str, str], *, query: str = "", signed: bool = True) -> tuple[int, str, BaseException | None]:
    """POST a form to the app over raw ASGI, signed the way Twilio signs webhooks."""
    settings = server.settings
    form = {"AccountSid": settings.twilio_account_sid, **form}
    url = f"https://{settings.public_host}{path}" + (f"?{query}" if query else "")
    signature = RequestValidator(settings.twilio_auth_token).compute_signature(url, form) if signed else ""
    body = urllib.parse.urlencode(form).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [
            (b"host", settings.public_host.encode()),
            (b"content-type", b"application/x-www-form-urlencoded"),
            (b"content-length", str(len(body)).encode()),
            (b"x-twilio-signature", signature.encode()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8080),
    }
    incoming = [{"type": "http.request", "body": body, "more_body": False}]
    sent: list[dict] = []

    async def receive() -> dict:
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.append(message)

    async def run() -> BaseException | None:
        try:
            await server.app(scope, receive, send)
        except Exception as exc:
            return exc
        return None

    error = asyncio.run(run())
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    text = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body").decode()
    return status, text, error


class SignedWebhookTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(server, "settings", _settings())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user_sid = "CAsignedtestuser"
        self.addCleanup(server.hub.drop, self.user_sid)

    def _dialing_session(self, outbound_sid: str):
        session = server.hub.start(self.user_sid)
        server.hub.bind_outbound(self.user_sid, outbound_sid)
        session.stage = "dialing"
        return session

    def test_signed_task_twiml_returns_relay(self) -> None:
        status, text, error = _post(
            "/twiml/task",
            {"CallSid": "CAoutbound"},
            query=f"userCallSid={self.user_sid}",
        )
        self.assertIsNone(error)
        self.assertEqual(status, 200)
        self.assertIn("<ConversationRelay", text)
        self.assertIn("/ws/task", text)

    def test_unsigned_task_twiml_is_refused(self) -> None:
        status, _, error = _post(
            "/twiml/task",
            {"CallSid": "CAoutbound"},
            query=f"userCallSid={self.user_sid}",
            signed=False,
        )
        self.assertIsNone(error)
        self.assertEqual(status, 403)

    def test_gym_call_ending_before_sidecar_joins_fails_at_once(self) -> None:
        session = self._dialing_session("CAoutdropped")
        status, _, error = _post("/call-status", {"CallSid": "CAoutdropped", "CallStatus": "completed"})
        self.assertIsNone(error)
        self.assertEqual(status, 200)
        self.assertEqual(session.stage, "failed")
        self.assertEqual(session.updates.get_nowait().text, TASK_DROPPED_SPOKEN)

    def test_completed_after_sidecar_joined_is_left_to_the_socket(self) -> None:
        session = self._dialing_session("CAoutjoined")
        session.stage = "talking"
        _post("/call-status", {"CallSid": "CAoutjoined", "CallStatus": "completed"})
        self.assertEqual(session.stage, "talking")
        self.assertTrue(session.updates.empty())

    def test_status_from_an_older_gym_call_is_ignored(self) -> None:
        session = self._dialing_session("CAoutold")
        server.hub.bind_outbound(self.user_sid, "CAoutnew")
        _post("/call-status", {"CallSid": "CAoutold", "CallStatus": "failed"})
        self.assertEqual(session.stage, "dialing")
        _post("/call-status", {"CallSid": "CAoutnew", "CallStatus": "busy"})
        self.assertEqual(session.stage, "failed")
        self.assertEqual(session.updates.get_nowait().text, TASK_FAILED_SPOKEN)


if __name__ == "__main__":
    unittest.main()
