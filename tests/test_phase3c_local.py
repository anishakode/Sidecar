"""Local Phase 3C checks that do not place a live Twilio call."""

from __future__ import annotations

import unittest

from twilio.request_validator import RequestValidator

from app.config import Settings, load_settings
from app.main import (
    RECONNECT_GRACE_SECONDS,
    SILENCE_SECONDS,
    TASK_CONNECT_TIMEOUT_SECONDS,
    TASK_TOTAL_TIMEOUT_SECONDS,
    _speaker_event,
)
from app.prompts import SILENCE_GOODBYE, SILENCE_PROMPT, TASK_TIMEOUT_SPOKEN
from app.security import (
    public_http_url,
    public_ws_url,
    validate_http_request,
    validate_signed_url,
)
from app.twiml import caller_relay_twiml, task_relay_twiml
from app.prompts import CALLER_HINTS, WELCOME_GREETING


def _settings(**overrides: object) -> Settings:
    values = {
        "google_api_key": "test-key",
        "public_host": "example.test",
        "port": 8080,
        "gemini_model": "gemini-3.5-flash-lite",
        "gemini_fallback_model": "gemini-3.1-flash-lite",
        "tts_provider": "Google",
        "tts_voice": "en-US-Journey-D",
        "twilio_account_sid": "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "twilio_auth_token": "test-auth-token",
        "twilio_from_number": "+15555550100",
        "mock_ivr_number": "+15555550101",
        "validate_signatures": True,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


class Phase3CLocalTests(unittest.TestCase):
    def test_signed_webhook_accepts_twilio_signature(self) -> None:
        settings = _settings()
        url = public_http_url(settings, "/twiml")
        params = {
            "CallSid": "CAaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "AccountSid": settings.twilio_account_sid,
        }
        signature = RequestValidator(settings.twilio_auth_token).compute_signature(
            url, params
        )
        self.assertTrue(
            validate_http_request(
                settings,
                url=url,
                params=params,
                signature=signature,
            )
        )
        self.assertFalse(
            validate_http_request(
                settings,
                url=url,
                params=params,
                signature="",
            )
        )
        self.assertFalse(
            validate_http_request(
                settings,
                url=url,
                params={"CallSid": "CAchanged"},
                signature=signature,
            )
        )

    def test_query_string_stays_on_signed_url(self) -> None:
        settings = _settings()
        url = public_http_url(settings, "/twiml/task", "userCallSid=CAuser")
        self.assertEqual(url, "https://example.test/twiml/task?userCallSid=CAuser")
        signature = RequestValidator(settings.twilio_auth_token).compute_signature(
            url, {}
        )
        self.assertTrue(
            validate_signed_url(settings, url=url, params={}, signature=signature)
        )
        self.assertFalse(
            validate_signed_url(
                settings,
                url=public_http_url(settings, "/twiml/task"),
                params={},
                signature=signature,
            )
        )

    def test_websocket_signature_accepts_https_or_wss(self) -> None:
        settings = _settings()
        validator = RequestValidator(settings.twilio_auth_token)
        https_url = public_http_url(settings, "/ws")
        wss_url = public_ws_url(settings, "/ws")
        https_sig = validator.compute_signature(https_url, {})
        wss_sig = validator.compute_signature(wss_url, {})
        self.assertTrue(
            validate_signed_url(
                settings, url=https_url, params={}, signature=https_sig
            )
        )
        self.assertTrue(
            validate_signed_url(settings, url=wss_url, params={}, signature=wss_sig)
        )

    def test_signatures_can_be_turned_off_for_local_checks(self) -> None:
        settings = _settings(validate_signatures=False)
        self.assertTrue(
            validate_http_request(
                settings,
                url=public_http_url(settings, "/twiml"),
                params={},
                signature="",
            )
        )

    def test_twiml_enables_reconnect_and_speaker_events(self) -> None:
        xml = caller_relay_twiml(
            ws_url="wss://example.test/ws",
            greeting=WELCOME_GREETING,
            provider="Google",
            voice="en-US-Journey-D",
            hints=CALLER_HINTS,
        )
        self.assertIn('applicationReconnect="true"', xml)
        self.assertIn('events="speaker-events"', xml)
        task = task_relay_twiml(
            ws_url="wss://example.test/ws/task",
            provider="Google",
            voice="en-US-Journey-D",
            user_call_sid="CAuser",
        )
        self.assertIn('applicationReconnect="true"', task)

    def test_silence_and_timeout_copy(self) -> None:
        self.assertIn("still there", SILENCE_PROMPT.lower())
        self.assertIn("hang up", SILENCE_GOODBYE.lower())
        self.assertIn("too long", TASK_TIMEOUT_SPOKEN.lower())
        self.assertGreaterEqual(SILENCE_SECONDS, 6)
        self.assertGreaterEqual(RECONNECT_GRACE_SECONDS, 10)
        self.assertEqual(TASK_CONNECT_TIMEOUT_SECONDS, 25)
        self.assertEqual(TASK_TOTAL_TIMEOUT_SECONDS, 300)

    def test_speaker_event_shapes(self) -> None:
        self.assertEqual(
            _speaker_event(
                {"type": "info", "name": "agentSpeaking", "value": "off"}
            ),
            ("agentSpeaking", False),
        )
        self.assertEqual(
            _speaker_event({"type": "clientSpeaking", "value": "on"}),
            ("clientSpeaking", True),
        )
        self.assertIsNone(_speaker_event({"type": "prompt", "voicePrompt": "hi"}))

    def test_live_settings_keep_signatures_on_by_default(self) -> None:
        settings = load_settings()
        self.assertTrue(settings.validate_signatures)


if __name__ == "__main__":
    unittest.main()
