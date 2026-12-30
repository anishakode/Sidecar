"""Phase 4C hosting: call limits, closed company lines, and receipts that cannot be sent."""

from __future__ import annotations

import asyncio
import os
import tempfile
import tomllib
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import app.limits as limits_module
import app.main as server
from app.agent import TaskAgent
from app.call_log import CallLogBook
from app.config import load_settings
from app.goals import PHARMACY_REFILL
from app.limits import CallLimits
from app.prompts import (
    CALL_TIME_UP,
    CALLS_BUSY,
    CALLS_DAILY_LIMIT,
    CALLS_UNAVAILABLE,
    TASK_SMS_SENT,
    TASK_SMS_UNAVAILABLE,
    TASK_SMS_UNAVAILABLE_NO_REFERENCE,
)
from app.sms import receipt_unreachable, send_receipt
from test_phase4a_caller_loop_local import CallerLoopTests, FakeSocket, SlowChat
from test_phase4a_signed_local import _post, _settings

ROOT = Path(__file__).resolve().parent.parent


class ReceiptReachTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = replace(_settings(), sms_receipts=True, sms_from="Sidecar")

    def test_only_plus_one_numbers_are_skipped(self) -> None:
        self.assertTrue(receipt_unreachable(self.settings, "+14155550123"))
        self.assertFalse(receipt_unreachable(self.settings, "+447700900000"))
        self.assertFalse(receipt_unreachable(self.settings, ""))
        self.assertFalse(receipt_unreachable(replace(self.settings, sms_from="+14155550100"), "+14155550123"))
        self.assertFalse(receipt_unreachable(replace(self.settings, sms_receipts=False), "+14155550123"))

    def test_sender_never_tries_a_plus_one_number(self) -> None:
        with mock.patch("app.sms.Client") as client:
            sent, _ = send_receipt(self.settings, "+14155550123", "hello")
        self.assertFalse(sent)
        client.assert_not_called()

    def _receipt(self, number: str, reference: str = "4129"):
        with tempfile.TemporaryDirectory() as tmp:
            logs = CallLogBook(Path(tmp))
            session = server.hub.start("CAreceipt")
            self.addCleanup(server.hub.drop, "CAreceipt")
            session.caller_number = number
            session.agent.result_outcome = "cancelled"
            session.agent.result_reference = reference
            board = logs.start("CAreceipt")
            sender = mock.Mock(return_value=(True, "delivered"))
            with mock.patch.multiple(server, settings=self.settings, call_logs=logs, send_receipt=sender):
                asyncio.run(server._send_receipt(session))
            return session.updates.get_nowait().text, sender, board

    def test_us_caller_hears_why_there_is_no_text(self) -> None:
        said, sender, board = self._receipt("+14155550123")
        self.assertEqual(said, TASK_SMS_UNAVAILABLE)
        self.assertEqual(board.receipt["status"], "skipped")
        self.assertIn("4129", board.receipt["body"])
        sender.assert_not_called()
        said, _, _ = self._receipt("+14155550123", reference="")
        self.assertEqual(said, TASK_SMS_UNAVAILABLE_NO_REFERENCE)

    def test_uk_caller_still_gets_the_text(self) -> None:
        said, sender, _ = self._receipt("+447700900000")
        self.assertEqual(said, TASK_SMS_SENT)
        sender.assert_called_once()


class CompanyLineTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(server, "settings", _settings())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(server.hub.drop, "CAcompany")

    def _answer(self, path: str, caller: str) -> str:
        status, text, error = _post(path, {"CallSid": "CAline", "From": caller})
        self.assertIsNone(error)
        self.assertEqual(status, 200)
        return text

    def test_outside_callers_are_rejected(self) -> None:
        server.hub.start("CAcompany").stage = "dialing"
        for path in ("/ivr", "/pharmacy"):
            self.assertIn("<Reject/>", self._answer(path, "+447700900999"))

    def test_sidecar_number_alone_is_not_enough(self) -> None:
        self.assertIn("<Reject/>", self._answer("/ivr", server.settings.twilio_from_number))

    def test_sidecar_is_answered_by_the_company_it_called(self) -> None:
        server.hub.start("CAcompany").stage = "dialing"
        self.assertNotIn("<Reject/>", self._answer("/ivr", server.settings.twilio_from_number))
        self.assertIn("<Reject/>", self._answer("/pharmacy", server.settings.twilio_from_number))
        server.hub.drop("CAcompany")
        server.hub.start("CAcompany", TaskAgent(goal=PHARMACY_REFILL)).stage = "dialing"
        self.assertNotIn("<Reject/>", self._answer("/pharmacy", server.settings.twilio_from_number))


class CallLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.limits = CallLimits()
        self.base = _settings()

    def test_limits_are_off_by_default(self) -> None:
        self.assertFalse(self.base.call_limits_on)
        self.assertEqual(asyncio.run(self.limits.admit(self.base, "CA1")), "")
        self.assertEqual(self.limits.active, {})

    def test_calls_at_once(self) -> None:
        settings = replace(self.base, max_active_calls=1)

        async def flow() -> None:
            self.assertEqual(await self.limits.admit(settings, "CA1"), "")
            self.assertEqual(await self.limits.admit(settings, "CA1"), "")
            self.assertEqual(await self.limits.admit(settings, "CA2"), CALLS_BUSY)
            self.limits.release("CA1")
            self.assertEqual(await self.limits.admit(settings, "CA3"), "")

        asyncio.run(flow())

    def test_a_call_that_never_connects_frees_its_place(self) -> None:
        settings = replace(self.base, max_active_calls=1)

        async def flow() -> None:
            await self.limits.admit(settings, "CA1")
            self.limits.active["CA1"].at -= limits_module.CONNECT_GRACE_SECONDS + 1
            self.assertEqual(await self.limits.admit(settings, "CA2"), "")

        asyncio.run(flow())

    def test_daily_limit_uses_history_and_new_calls(self) -> None:
        settings = replace(self.base, max_daily_calls=2)

        async def flow() -> None:
            with mock.patch.object(limits_module, "recent_calls", return_value={"CAold", "CA1"}):
                self.assertEqual(await self.limits.admit(settings, "CA1"), "")
                self.assertEqual(await self.limits.admit(settings, "CA2"), CALLS_DAILY_LIMIT)

        asyncio.run(flow())

    def test_simultaneous_callers_cannot_pass_the_daily_limit(self) -> None:
        settings = replace(self.base, max_daily_calls=1)

        async def flow() -> list[str]:
            with mock.patch.object(limits_module, "recent_calls", return_value=set()):
                return await asyncio.gather(*(self.limits.admit(settings, f"CA{i}") for i in range(3)))

        self.assertEqual(sorted(asyncio.run(flow())), ["", CALLS_DAILY_LIMIT, CALLS_DAILY_LIMIT])

    def test_unreadable_history_turns_callers_away(self) -> None:
        settings = replace(self.base, max_daily_calls=2)
        with mock.patch.object(limits_module, "recent_calls", side_effect=RuntimeError("down")):
            self.assertEqual(asyncio.run(self.limits.admit(settings, "CA1")), CALLS_UNAVAILABLE)

    def test_history_counts_only_real_inbound_calls(self) -> None:
        def call(sid: str, status: str, duration: str | None, direction: str = "inbound"):
            return SimpleNamespace(sid=sid, status=status, duration=duration, direction=direction)

        client = mock.Mock()
        client.calls.list.return_value = [
            call("CAlong", "completed", "240"),
            call("CAlive", "in-progress", None),
            call("CAshort", "completed", "6"),
            call("CAout", "completed", "240", "outbound-api"),
        ]
        with mock.patch.object(limits_module, "_client", return_value=client):
            self.assertEqual(limits_module.recent_calls(self.base), {"CAlong", "CAlive"})

    def test_time_limit_ends_the_call(self) -> None:
        settings = replace(self.base, caller_time_limit=1)

        async def flow() -> None:
            with mock.patch.object(limits_module, "cap_call") as cap, mock.patch.object(
                limits_module, "end_call_with"
            ) as end:
                await self.limits.admit(settings, "CA1")
                await asyncio.wait_for(self.limits.active["CA1"].timer, 5)
                cap.assert_called_once_with(settings, "CA1", 1 + limits_module.BACKSTOP_SECONDS)
                end.assert_called_once_with(settings, "CA1", CALL_TIME_UP)
            self.assertEqual(self.limits.active, {})

        asyncio.run(flow())

    def test_hanging_up_cancels_the_time_limit(self) -> None:
        settings = replace(self.base, caller_time_limit=600)

        async def flow() -> None:
            await self.limits.admit(settings, "CA1")
            timer = self.limits.active["CA1"].timer
            self.limits.release("CA1")
            await asyncio.sleep(0)
            self.assertTrue(timer.cancelled())

        asyncio.run(flow())

    def test_webhook_turns_away_extra_callers(self) -> None:
        settings = replace(self.base, max_active_calls=1)
        with mock.patch.multiple(server, settings=settings, limits=self.limits):
            _, first, _ = _post("/twiml", {"CallSid": "CA1"})
            _, second, _ = _post("/twiml", {"CallSid": "CA2"})
        self.assertIn("<ConversationRelay", first)
        self.assertIn(CALLS_BUSY, second)
        self.assertNotIn("<ConversationRelay", second)


class LimitWiringTests(unittest.TestCase):
    run_call = CallerLoopTests.run_call

    def test_caller_line_connects_and_releases_its_place(self) -> None:
        limits = CallLimits()
        limits.active["CAloop"] = limits_module._Admitted(at=0)

        async def body(_socket: FakeSocket, _chat: SlowChat) -> None:
            self.assertTrue(limits.active["CAloop"].connected)

        with mock.patch.object(server, "limits", limits):
            self.run_call(body)
        self.assertNotIn("CAloop", limits.active)


class HostingConfigTests(unittest.TestCase):
    def test_fly_config_keeps_one_machine_awake_with_limits(self) -> None:
        config = tomllib.loads((ROOT / "fly.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["http_service"]["auto_stop_machines"], "off")
        self.assertEqual(config["http_service"]["checks"][0]["path"], "/health")
        for name in ("CALLER_TIME_LIMIT_SECONDS", "MAX_ACTIVE_CALLS", "MAX_DAILY_CALLS"):
            self.assertGreater(int(config["env"][name]), 0)

    def test_image_leaves_secrets_out(self) -> None:
        lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("*", lines)
        self.assertEqual([line for line in lines if line.startswith("!")], ["!requirements.txt", "!app/"])

    def test_fly_app_name_fills_in_the_public_host(self) -> None:
        env = {"PUBLIC_HOST": "", "NGROK_URL": "", "FLY_APP_NAME": "demo", "MAX_DAILY_CALLS": "5"}
        with mock.patch.dict(os.environ, env):
            settings = load_settings()
        self.assertEqual(settings.public_host, "demo.fly.dev")
        self.assertEqual(settings.max_daily_calls, 5)


del CallerLoopTests

if __name__ == "__main__":
    unittest.main()
