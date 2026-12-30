"""Riverside Pharmacy and the shared task brain."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from dataclasses import replace
from unittest import mock

import app.main as server
from app import pharmacy
from app.agent import TaskAgent
from app.call_log import CallLogBook
from app.crm import MockCRM
from app.goals import GOALS, GYM_CANCEL, PHARMACY_REFILL
from app.intent import mentioned_task, requested_task, wants_end_call, wants_stop_task
from app.ivr import pharmacy_choose_twiml, pharmacy_entry_twiml, pharmacy_welcome_twiml
from app.menus import parse_menu
from app.offers import pick_option
from app.prompts import TASK_ANSWER_ACK, TASK_FAILED_SPOKEN, TASK_NOT_CONFIGURED, TASK_WHICH, for_company
from app.simulator import PHARMACY_SCENARIOS, run_many
from app.sms import SMS_LIMIT, receipt_text
from test_phase4a_caller_loop_local import CallerLoopTests, FakeSocket, SlowChat

SLOTS = ("this afternoon", "tomorrow morning")


def scripted(*moves: dict) -> object:
    queue = list(moves)

    def llm(_system: str, _prompt: str) -> str:
        return json.dumps(queue.pop(0) if queue else {"action": "wait"})

    return llm


def at_choice(llm=None) -> TaskAgent:
    agent = TaskAgent(goal=PHARMACY_REFILL)
    agent.on_company(pharmacy.PHARMACIST_GREETING)
    agent.llm = llm
    agent.on_company("I can see the prescription for Alex Morgan. Would they like to collect it this afternoon or tomorrow morning?")
    return agent


class MenuTests(unittest.TestCase):
    def test_say_or_press_menus(self) -> None:
        for text in (
            "Say or press 1 for opening hours. Say or press 2 for prescription refills.",
            "say or press one for opening hours say or press two for prescription refills",
            "Say opening hours, or press 1. Say prescription refills, or press 2.",
        ):
            with self.subTest(text=text):
                self.assertEqual([(c.key, c.label) for c in parse_menu(text)], [("1", "opening hours"), ("2", "prescription refills")])

    def test_layout_shuffles_and_refill_is_chosen(self) -> None:
        keys = set()
        for seed in range(20):
            layout = pharmacy.make_pharmacy_layout(seed)
            keys.add(layout.key_for("refill"))
            decision = TaskAgent(goal=PHARMACY_REFILL).on_company(f"{pharmacy.WELCOME} {layout.menu_line()}")
            self.assertEqual(decision.digits, layout.key_for("refill"))
        self.assertGreater(len(keys), 1)


class KeypadTests(unittest.TestCase):
    def asked(self, llm=None) -> TaskAgent:
        agent = TaskAgent(goal=PHARMACY_REFILL, llm=llm)
        decision = agent.on_company(pharmacy.ENTRY_LINE)
        self.assertEqual(decision.action, "ask_user")
        self.assertFalse(decision.tell_company_to_hold)
        return agent

    def test_types_exactly_the_callers_digits(self) -> None:
        for said in ("482913", "4 8 2 9 1 3", "four eight two nine one three", "482-913", "It's 482,913."):
            with self.subTest(said=said):
                self.assertEqual(self.asked().on_answer(said).digits, "482913#")

    def test_wrong_length_is_asked_again(self) -> None:
        agent = self.asked()
        again = agent.on_answer("4829")
        self.assertEqual(again.action, "ask_user")
        self.assertTrue(agent.is_entry_question(again.question))
        self.assertEqual(agent.on_answer("482913").digits, "482913#")

    def test_gemini_cannot_type_other_digits(self) -> None:
        agent = self.asked(scripted({"action": "press", "digits": "#"}, {"action": "press", "digits": "111111#"}))
        decision = agent.on_answer("482913")
        self.assertEqual(decision.digits, "482913#")
        self.assertTrue(decision.guard)

    def test_split_entry_prompt(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        self.assertEqual(agent.on_company("Please enter your six digit prescription number on the keypad,").action, "ask_user")
        agent.on_company("then press hash.")
        self.assertEqual(agent.on_answer("482913").digits, "482913#")

    def test_split_rejection_asks_once(self) -> None:
        agent = self.asked()
        agent.on_answer("111111")
        agent.llm = scripted({"action": "ask_user", "question": "They could not find that prescription number. What is it?"})
        self.assertEqual(agent.on_company(pharmacy.ENTRY_WRONG).action, "ask_user")
        self.assertEqual(agent.on_company(pharmacy.ENTRY_LINE).action, "wait")
        self.assertEqual(agent.on_answer("482913").digits, "482913#")

    def test_gym_never_types_a_number(self) -> None:
        agent = TaskAgent(goal=GYM_CANCEL, llm=scripted({"action": "press", "digits": "482913"}))
        self.assertNotEqual(agent.on_company("For membership press 1.").digits, "482913")


class ChoiceTests(unittest.TestCase):
    def test_pick_option(self) -> None:
        cases = {
            "Tomorrow morning please": "tomorrow morning",
            "today": "this afternoon",
            "The first one": "this afternoon",
            "not today, tomorrow": "tomorrow morning",
            "I am just checking that with my client.": "",
            "I'm not sure": "",
            "this afternoon or tomorrow": "",
        }
        for said, wanted in cases.items():
            with self.subTest(said=said):
                self.assertEqual(pick_option(said, SLOTS), wanted)

    def test_choice_is_relayed(self) -> None:
        agent = at_choice()
        self.assertIn("this afternoon or tomorrow morning", agent.awaiting_question)
        self.assertEqual(agent.on_answer("Tomorrow.").say, "My client would like to collect it tomorrow morning.")

    def test_gemini_cannot_choose_or_flip(self) -> None:
        agent = at_choice(scripted({"action": "say", "say": "This afternoon please."}))
        self.assertTrue(agent.awaiting_question)
        agent.llm = scripted({"action": "say", "say": "My client would like this afternoon."})
        self.assertIn("tomorrow morning", agent.on_answer("Tomorrow.").say)

    def test_crossed_still_there_is_dropped(self) -> None:
        agent = at_choice()
        agent.on_answer("Tomorrow.")
        self.assertTrue(agent.on_company_during_relay("Hello? Are you still there?"))
        self.assertFalse(agent.on_company_during_relay("I have booked the refill for collection tomorrow morning."))

    def test_short_connection_is_not_announced_as_hold(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        self.assertEqual(agent.on_company(pharmacy.ENTRY_OK).caller_update, "")

    def test_result_names_the_pickup(self) -> None:
        agent = at_choice()
        agent.on_answer("Today.")
        done = agent.on_company("I have booked the refill for collection this afternoon. Your reference is 4, 8, 2, 1. That is 4, 8, 2, 1. Is there anything else?")
        self.assertEqual(done.action, "done")
        self.assertIn("collection this afternoon", agent.result_line())
        self.assertEqual(agent.result_reference, "4821")


class TaskLineTests(unittest.TestCase):
    def test_still_there_during_relay_does_not_repeat_the_answer(self) -> None:
        async def flow() -> None:
            agent = at_choice()
            session = server.hub.start("CArelay", agent)
            session.stage = "asking"
            socket = FakeSocket()
            with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                server, call_logs=CallLogBook(Path(tmp)), websocket_allowed=lambda *_: True, PERSON_SETTLE_SECONDS=0.05
            ):
                task = asyncio.create_task(server.task_websocket(socket))
                socket.push(type="setup", callSid="CAout", customParameters={"userCallSid": "CArelay"})
                await asyncio.sleep(0.05)
                session.answers.put_nowait("Tomorrow morning.")
                await asyncio.sleep(0.1)
                socket.say("Hello? Are you still there?")
                await asyncio.sleep(0.3)
                socket.inbox.put_nowait(None)
                await asyncio.wait_for(task, 5)
            server.hub.drop("CArelay")
            self.assertEqual(socket.spoken(), ["My client would like to collect it tomorrow morning."])

        asyncio.run(flow())


class CompanyTests(unittest.TestCase):
    def test_twiml(self) -> None:
        layout = pharmacy.make_pharmacy_layout(1)
        ET.fromstring(pharmacy_welcome_twiml(layout, "https://x.test"))
        entry = ET.fromstring(pharmacy_choose_twiml(layout, layout.key_for("refill"), "https://x.test")).find("Gather")
        assert entry is not None
        self.assertEqual(entry.get("numDigits"), "6")
        self.assertIn("cannot find", pharmacy_entry_twiml("111111", "", rep_relay="", misses=1))
        self.assertIn("Goodbye", pharmacy_entry_twiml("111111", "", rep_relay="", misses=3))
        self.assertIn(pharmacy.ENTRY_OK, pharmacy_entry_twiml(pharmacy.DEMO_RX, "", rep_relay=""))

    def test_pharmacist_waits_for_a_choice(self) -> None:
        rep = pharmacy.Pharmacist(MockCRM())
        rep.on_heard("Hi, I am an AI assistant. My client would like to refill their prescription.")
        self.assertEqual(rep.state, "slot")
        rep.on_heard("One moment please, I am just checking that with my client.")
        self.assertIsNone(rep.reference)
        rep.on_heard("My client would like to collect it tomorrow morning.")
        self.assertEqual(rep.slot, "tomorrow morning")

    def test_simulated_calls(self) -> None:
        results = run_many(len(PHARMACY_SCENARIOS) * 3, noise=True, scenarios=PHARMACY_SCENARIOS)
        self.assertEqual([r.reason for r in results if not r.passed], [])

    def test_receipt(self) -> None:
        text = receipt_text(company=PHARMACY_REFILL.company, outcome="refill_booked", reference="4821", decisions=[], detail="tomorrow morning")
        self.assertIn("tomorrow morning", text)
        self.assertIn("4821", text)
        self.assertLessEqual(len(text), SMS_LIMIT)


class CallerTests(unittest.TestCase):
    run_call = CallerLoopTests.run_call

    def test_intent(self) -> None:
        self.assertEqual(requested_task("Refill my prescription."), "pharmacy")
        self.assertEqual(requested_task("Cancel my gym membership."), "gym")
        self.assertEqual(requested_task("Don't refill my prescription."), "")
        self.assertEqual(mentioned_task("I need the pharmacy."), "pharmacy")
        self.assertTrue(wants_stop_task("Stop the pharmacy call."))
        self.assertFalse(wants_end_call("Refill my prescription and then hang up"))
        self.assertEqual(set(GOALS), {"gym", "pharmacy"})

    def with_pharmacy(self):
        return mock.patch.object(server, "settings", replace(server.settings, mock_pharmacy_number="+15555550102"))

    def test_dials_the_pharmacy(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            dialed: list[str] = []
            with self.with_pharmacy(), mock.patch.object(server, "place_gym_call", lambda _s, _c, to: dialed.append(to) or "CAp"):
                socket.say("Refill my prescription.")
                await asyncio.sleep(0.3)
                self.assertEqual(dialed, ["+15555550102"])
                self.assertIn("Riverside Pharmacy", socket.spoken()[-1])
                session = server.hub.get("CAloop")
                server.hub.note(session, "failed", TASK_FAILED_SPOKEN, kind="failed")
                await socket.wait_for(for_company(TASK_FAILED_SPOKEN, PHARMACY_REFILL.company, "pharmacy"))
                socket.say("Yes please.")
                await asyncio.sleep(0.3)
                self.assertEqual(dialed, ["+15555550102", "+15555550102"])

        self.run_call(body)

    def test_confirm_and_switch_company(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            with self.with_pharmacy():
                socket.say("Cancel my gym membership and refill my prescription.")
                await socket.wait_for(TASK_WHICH)
                socket.say("I need the pharmacy.")
                await socket.wait_for(PHARMACY_REFILL.ask)
                socket.say("Yes.")
                await asyncio.sleep(0.3)
                session = server.hub.get("CAloop")
                self.assertEqual(session.agent.goal.id, "pharmacy")
                session.result_line = "Done. Booked."
                server.hub.note(session, "done", session.result_line, kind="result")
                await socket.wait_for("Done. Booked.")
                socket.say("Cancel my gym membership.")
                await asyncio.sleep(0.3)
                self.assertEqual(server.hub.get("CAloop").agent.goal.id, "gym")

        self.run_call(body)

    def test_keypad_answer_has_no_extra_acknowledgement(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            agent = TaskAgent(goal=PHARMACY_REFILL)
            session = server.hub.start("CAloop", agent)
            server.hub.bind_outbound("CAloop", "CAout")
            server.hub.ask(session, agent.on_company(pharmacy.ENTRY_LINE).question)
            socket.push(type="info", name="clientSpeaking", value="off")
            await socket.wait_for(session.pending_question)
            socket.say("482913")
            self.assertEqual(await asyncio.wait_for(session.answers.get(), 2), "482913")
            await asyncio.sleep(0.1)
            self.assertNotIn(TASK_ANSWER_ACK, socket.spoken())

        with mock.patch.object(server, "ANSWER_SETTLE_SECONDS", 0.05):
            self.run_call(body)

    def test_unconfigured_pharmacy(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            with mock.patch.object(server, "settings", replace(server.settings, mock_pharmacy_number="")):
                socket.say("Refill my prescription.")
                await socket.wait_for(for_company(TASK_NOT_CONFIGURED, PHARMACY_REFILL.company, "pharmacy"))

        self.run_call(body)


class ReviewTests(unittest.TestCase):
    run_call = CallerLoopTests.run_call

    def test_rejected_and_unclear_choices(self) -> None:
        cases = {
            "I can't do today": "tomorrow morning",
            "Today doesn't work": "tomorrow morning",
            "Anything but today": "tomorrow morning",
            "I don't want tomorrow": "this afternoon",
            "My client would like to collect it tomorrow morning, not this afternoon.": "tomorrow morning",
            "Tomorrow morning or this afternoon": "",
            "Tomorrow? No, today.": "",
            "Is this afternoon the only option?": "",
            "Which is earlier?": "",
        }
        for said, wanted in cases.items():
            with self.subTest(said=said):
                self.assertEqual(pick_option(said, SLOTS), wanted)

    def test_requests_that_are_not_requests(self) -> None:
        for said in (
            "Cancel my prescription refill",
            "Stop my prescription refill",
            "No need to refill my prescription",
            "What is a prescription refill?",
            "In order to call the pharmacy",
            "Did you refill my prescription?",
            "No need to cancel my gym membership",
            "Did you cancel my gym membership?",
        ):
            with self.subTest(said=said):
                self.assertEqual(requested_task(said), "")
        for said in ("Can you refill my prescription?", "Get my prescription refilled", "Refill my meds", "Are you able to refill my prescription?"):
            with self.subTest(said=said):
                self.assertEqual(requested_task(said), "pharmacy")

    def test_keypad_answers(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        for said, wanted in (
            ("Oh, 482913", "482913"),
            ("It's 482913. 482913", "482913"),
            ("I have one, 482913", "482913"),
            ("oh four eight two nine one", "048291"),
            ("double four eight two nine one", "448291"),
            ("482913 or 482914", ""),
        ):
            with self.subTest(said=said):
                self.assertEqual(agent._entry_from(said), wanted)

    def test_final_rejection_ends_the_task(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        agent.on_company(pharmacy.ENTRY_LINE)
        agent.on_answer("111111")
        self.assertEqual(agent.on_company(pharmacy.ENTRY_WRONG + " Goodbye.").action, "fail")

    def test_commas_and_wrong_booking(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        agent.on_company(pharmacy.PHARMACIST_GREETING)
        agent.on_company("Would they like to collect it, this afternoon or tomorrow morning?")
        self.assertEqual(agent.options, SLOTS)
        agent.on_answer("Tomorrow.")
        agent.on_company("I have booked the refill for collection, this afternoon. Your reference is 9718. Is there anything else?")
        self.assertEqual(agent.result_detail, "this afternoon")
        self.assertIn("different from what you chose, which was tomorrow morning", agent.result_line())

    def test_late_still_there_does_not_repeat(self) -> None:
        agent = at_choice()
        agent.on_answer("Tomorrow.")
        agent.llm = scripted({"action": "say", "say": "My client would like to collect it tomorrow morning."})
        self.assertEqual(agent.on_company("Hello, are you still there?").say, "Yes, I am still here.")

    def test_finished_task_is_not_offered_again(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            session = server.hub.start("CAloop", TaskAgent(goal=PHARMACY_REFILL))
            session.result_line = "Done. Booked."
            server.hub.note(session, "done", session.result_line, kind="result")
            socket.push(type="info", name="clientSpeaking", value="off")
            await socket.wait_for("Done. Booked.")
            socket.say("Is my prescription ready?")
            await asyncio.sleep(0.2)
            self.assertTrue(socket.spoken()[-1].startswith("That is already done."))

        self.run_call(body)


del CallerLoopTests

if __name__ == "__main__":
    unittest.main()
