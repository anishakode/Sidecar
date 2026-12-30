"""The private, view-only live dashboard."""

from __future__ import annotations

import json
import logging
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import app.main as server
from app.agent import Decision, TaskAgent
from app.call_log import CallLogBook
from app.calls import CallHub
from app.dashboard import Dashboard, QuietPolling, task_snapshot
from app.goals import PHARMACY_REFILL
from app.prompts import TASK_FAILED_SPOKEN

TOKEN = "test-dashboard-token-123"


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.logs = CallLogBook(Path(self.tmp.name))
        self.hub = CallHub()
        self.board = Dashboard(TOKEN)

    def state(self) -> list[dict]:
        response = self.board.state(f"Bearer {TOKEN}", self.logs, self.hub)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.body)["calls"]

    def test_needs_the_private_token(self) -> None:
        for header in ("", "Bearer", "Bearer wrong", TOKEN, f"Basic {TOKEN}", "Bearer é"):
            with self.subTest(header=header):
                self.assertEqual(self.board.state(header, self.logs, self.hub).status_code, 401)
        self.assertEqual(self.state(), [])

    def test_short_tokens_are_replaced(self) -> None:
        self.assertGreaterEqual(len(Dashboard("short").token), 16)
        self.assertNotEqual(Dashboard().token, Dashboard().token)

    def test_page_holds_no_data_and_is_locked_down(self) -> None:
        page = self.board.page()
        self.assertNotIn(TOKEN.encode(), page.body)
        self.assertIn("frame-ancestors 'none'", page.headers["content-security-policy"])
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertNotIn(b"innerHTML", page.body)

    def test_routes_are_read_only(self) -> None:
        routes = {r.path: r.methods for r in server.app.routes if getattr(r, "path", "").startswith("/dashboard")}
        self.assertEqual(set(routes), {"/dashboard", "/dashboard/state"})
        for methods in routes.values():
            self.assertTrue(methods <= {"GET", "HEAD"})

    def test_live_call(self) -> None:
        log = self.logs.start("CAboard123456")
        log.you("Refill my prescription.")
        session = self.hub.start("CAboard123456", TaskAgent(goal=PHARMACY_REFILL))
        log.mark_gym_call("pharmacy")
        log.gym("Welcome to Riverside Pharmacy.")
        log.sidecar_to_gym("Pressed 2.")
        log.decision(Decision("wait"))
        log.decision(Decision("press", source="guard", guard="key 9 was not offered"))
        self.hub.ask(session, "What is your prescription number?")
        call = self.state()[0]
        self.assertTrue(call["live"])
        self.assertEqual(call["id"], "123456")
        self.assertEqual(call["task"]["company"], "Riverside Pharmacy")
        self.assertEqual(call["task"]["stage"], "asking")
        self.assertEqual(call["task"]["question"], "What is your prescription number?")
        kinds = [(t["side"], t["kind"]) for t in call["turns"]]
        self.assertIn(("caller", "caller"), kinds)
        self.assertIn(("caller", "event"), kinds)
        self.assertIn(("company", "company"), kinds)
        self.assertIn(("company", "press"), kinds)
        self.assertNotIn("decision", [k for _s, k in kinds])
        self.assertEqual(call["turns"][-1]["text"], "key 9 was not offered")

    def test_result_receipt_and_ended_call(self) -> None:
        log = self.logs.start("CAboard")
        agent = TaskAgent(goal=PHARMACY_REFILL, result_outcome="refill_booked", result_reference="9718", result_detail="tomorrow morning")
        session = self.hub.start("CAboard", agent)
        session.caller_number = "+447700900123"
        self.hub.note(session, "done", agent.result_line(), kind="result")
        log.receipt = {"status": "delivered", "body": "Sidecar receipt", "reason": "delivered"}
        log.task = task_snapshot(session)
        self.hub.drop("CAboard")
        self.logs.finish("CAboard")
        call = self.state()[0]
        self.assertFalse(call["live"])
        self.assertEqual(call["task"]["reference"], "9718")
        self.assertIn("tomorrow morning", call["task"]["result"])
        self.assertNotIn("reference is", call["task"]["result"])
        self.assertEqual(call["receipt"]["status"], "delivered")
        self.assertNotIn("447700900123", json.dumps(call))

    def test_staff_member_is_named(self) -> None:
        log = self.logs.start("CAstaff")
        log.mark_gym_call("pharmacy")
        log.gym("Connecting you to a pharmacist.")
        log.gym("Hello, you are through to Priya.")
        log.gym("How can I help?")
        agent = TaskAgent(goal=PHARMACY_REFILL, person_seen=True, rep_name="Priya")
        self.hub.start("CAstaff", agent)
        who = [t["who"] for t in self.state()[0]["turns"] if t["kind"] == "company"]
        self.assertEqual(who, ["Pharmacy", "Priya", "Priya"])

    def test_failure_names_the_company(self) -> None:
        self.logs.start("CAfail")
        session = self.hub.start("CAfail", TaskAgent(goal=PHARMACY_REFILL))
        self.hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
        self.assertIn("pharmacy call", self.state()[0]["task"]["status"])

    def test_keeps_only_recent_calls(self) -> None:
        for i in range(8):
            self.logs.start(f"CA{i:06d}")
        calls = self.state()
        self.assertEqual([c["id"] for c in calls], ["000007", "000006", "000005", "000004", "000003"])

    def test_live_and_latest_finished_calls_come_first(self) -> None:
        first = self.logs.start("CA000001")
        second = self.logs.start("CA000002")
        self.logs.finish("CA000002")
        self.assertEqual([c["id"] for c in self.state()], ["000001", "000002"])
        self.logs.finish("CA000001")
        first.ended_at = second.ended_at + timedelta(seconds=1)
        self.assertEqual([c["id"] for c in self.state()], ["000001", "000002"])

    def test_polling_stays_out_of_the_access_log(self) -> None:
        def kept(path: str, status: int) -> bool:
            record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "", ("ip", "GET", path, "1.1", status), None)
            return QuietPolling().filter(record)

        self.assertFalse(kept("/dashboard/state", 200))
        self.assertTrue(kept("/dashboard/state", 401))
        self.assertTrue(kept("/health", 200))

    def test_link_file(self) -> None:
        path = self.board.save_link(8080, "example.test", Path(self.tmp.name) / "link.txt")
        self.assertEqual(path.read_text().splitlines(), [f"http://localhost:8080/dashboard#{TOKEN}", f"https://example.test/dashboard#{TOKEN}"])


if __name__ == "__main__":
    unittest.main()
