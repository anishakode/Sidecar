"""Speech that crosses between Sidecar and the company, from the 2026-12-30 live call."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import app.main as server
from app.agent import TaskAgent
from app.call_log import CallLogBook
from app.goals import GYM_CANCEL, PHARMACY_REFILL
from app.line_emulator import FakeChat
from app.rep import GymRep
from test_phase4a_caller_loop_local import CallerLoopTests, FakeSocket
from test_phase4a_local import agent_at_rep, scripted

DETAILS = "Can I take the member's full name and date of birth, please?"
OFFER = (
    "Thanks. I have found Alex's account on the monthly plan at £25 a month. Before I cancel, we can offer "
    "3 months at 0.5 price. So £12.50 a month. Would they like to take that offer? Or shall I go ahead and cancel?"
)
INTRO = {"action": "say", "say": "Hi, I am an AI assistant calling on behalf of my client to cancel their membership."}


def corrected_agent() -> TaskAgent:
    agent = agent_at_rep()
    agent.on_company("Hi, you are through to Sam. How can I help today?")
    agent.on_company(DETAILS)
    agent.on_answer("Alex Morgan, 15 March 1990.")
    agent.on_company("I am sorry, I cannot find a member with that name and date of birth. Could you check the details for me?")
    agent.on_answer("Sorry, Alex Morgan, 14 March 1990.")
    return agent


class CrossedSpeechTests(unittest.TestCase):
    def test_corrected_birthday_is_not_a_repeat(self) -> None:
        agent = corrected_agent()
        again = "The member's name is Alex Morgan and their date of birth is 14 March 1990."
        agent.transcript = [t for t in agent.transcript if t[0] != "YOU" or "AI" in t[1]]
        agent.transcript += [
            ("YOU", "The member's name is Alex Morgan and their date of birth is 15 March 1990."),
            ("YOU", f"I apologize for the confusion. {again}"),
        ]
        agent.heard_mark = len(agent.transcript)
        agent.llm = scripted({"action": "say", "say": again})
        decision = agent.on_company(DETAILS)
        self.assertEqual((decision.action, decision.guard), ("say", ""))

    def test_same_birthday_is_still_a_repeat(self) -> None:
        agent = TaskAgent()
        line = "The member's name is Alex Morgan and their date of birth is 14 March 1990."
        agent.transcript = [("YOU", line), ("YOU", line)]
        self.assertEqual(agent._times_said(line), 2)
        self.assertEqual(agent._times_said(line.replace("Morgan", "Taylor")), 0)

    def test_offer_replaces_an_old_question(self) -> None:
        agent = corrected_agent()
        self.assertEqual(agent.on_company(DETAILS).action, "ask_user")
        moved = agent.on_company(OFFER)
        self.assertEqual(moved.action, "ask_user")
        self.assertIn("3 months at half price", moved.question)
        self.assertTrue(agent.is_offer_question(moved.question))
        self.assertEqual(agent.on_company("Sure, take your time.").action, "wait")
        self.assertIn("decline", agent.on_answer("No, just cancel it.").say)

    def test_split_offer_moves_on_after_silence(self) -> None:
        agent = corrected_agent()
        agent.on_company(DETAILS)
        self.assertEqual(agent.on_company("Before I cancel, we can offer 3 months at half price.").action, "wait")
        moved = agent.on_company_silence()
        self.assertIn("half price", moved.question)

    def test_answer_to_an_old_question_is_not_an_offer_decision(self) -> None:
        agent = corrected_agent()
        agent.on_company(DETAILS)
        agent.on_company("Before I cancel, we can offer 3 months at half price.")
        moved = agent.on_answer("No, it is Alex Morgan, 14 March 1990.")
        self.assertEqual(moved.action, "ask_user")
        self.assertIn("half price", moved.question)
        self.assertFalse(agent.offer_decided)

    def test_pickup_choice_replaces_an_old_question(self) -> None:
        agent = TaskAgent(goal=PHARMACY_REFILL)
        agent.on_company("Hello, you are through to Priya at Riverside Pharmacy. How can I help?")
        agent.on_company("Can I take the member's full name?")
        self.assertTrue(agent.awaiting_question)
        moved = agent.on_company("Would they like to collect it this afternoon or tomorrow morning?")
        self.assertIn("tomorrow morning", moved.question)

    def test_rejected_details_ask_for_a_correction(self) -> None:
        agent = agent_at_rep(
            scripted(
                INTRO,
                {"action": "ask_user", "question": "Could you please provide your full name and date of birth?"},
                {"action": "say", "say": "The member's name is Alex Morgan and their date of birth is 15 March 1990."},
                {"action": "ask_user", "question": "They cannot find that member. Could you please confirm if these details are correct?"},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        agent.on_company(DETAILS)
        agent.on_answer("Alex Morgan, 15 March 1990.")
        decision = agent.on_company("I cannot find a member with that name and date of birth. Could you check the details for me?")
        self.assertEqual(decision.question, GYM_CANCEL.mismatch_question)


class RepLineTests(unittest.TestCase):
    def run_rep(self, body) -> list[str]:
        async def flow() -> list[str]:
            socket = FakeSocket()
            socket.url = SimpleNamespace(path="/ws/rep")
            with mock.patch.multiple(
                server,
                websocket_allowed=lambda *_: True,
                REP_SETTLE_SECONDS=0.05,
                REP_UNCLEAR_SECONDS=0.3,
                _speech_seconds=lambda _t: 0.0,
            ):
                task = asyncio.create_task(server.rep_websocket(socket))
                socket.push(type="setup", callSid="CArep")
                socket.say("I would like to cancel the membership.")
                await asyncio.sleep(0.6)
                await body(socket)
                socket.inbox.put_nowait(None)
                await asyncio.wait_for(task, 3)
            return socket.spoken()

        return asyncio.run(flow())

    def test_rep_waits_while_speech_continues(self) -> None:
        async def body(socket: FakeSocket) -> None:
            socket.say("I apologize for the confusion.")
            for _ in range(12):
                await asyncio.sleep(0.1)
                socket.push(type="prompt", voicePrompt="The member's", last=False)
            socket.say("The member's name is Alex Morgan, and their date of birth is 14 March 1990.")
            await asyncio.sleep(0.7)

        spoken = self.run_rep(body)
        self.assertFalse(any("did not quite get that" in line for line in spoken))
        self.assertIn("found Alex's account", spoken[-1])

    def test_rep_joins_speech_that_follows_an_interruption(self) -> None:
        async def body(socket: FakeSocket) -> None:
            socket.say("I apologize for the confusion.")
            await asyncio.sleep(1.0)
            socket.say("The member's name is Alex Morgan, and their date of birth is 14 March 1990.")
            await asyncio.sleep(0.7)

        heard: list[str] = []
        original = GymRep.on_heard

        def spy(rep: GymRep, text: str):
            heard.append(text)
            return original(rep, text)

        with mock.patch.object(GymRep, "on_heard", spy):
            spoken = self.run_rep(body)
        self.assertTrue(heard[-1].startswith("I apologize for the confusion. The member's name"), (heard, spoken))
        self.assertIn("did not quite get that", spoken[-2])
        self.assertIn("found Alex's account", spoken[-1])


class CallerSideTests(unittest.TestCase):
    run_call = CallerLoopTests.run_call

    def test_old_answer_is_dropped_when_the_question_changes(self) -> None:
        async def body(socket: FakeSocket, _chat) -> None:
            agent = corrected_agent()
            session = server.hub.start("CAloop", agent)
            old = agent.on_company(DETAILS).question
            server.hub.ask(session, old)
            socket.push(type="info", name="agentSpeaking", value="off")
            await socket.wait_for(old)
            socket.say("Alex Morgan.")
            await asyncio.sleep(0.1)
            new = agent.on_company(OFFER).question
            server.hub.ask(session, new)
            await socket.wait_for(new)
            await asyncio.sleep(server.ANSWER_SETTLE_SECONDS + 0.3)
            self.assertTrue(session.answers.empty())
            socket.say("No, just cancel it.")
            self.assertEqual(await asyncio.wait_for(session.answers.get(), 5), "No, just cancel it.")

        self.run_call(body)

    def test_dashboard_says_the_caller_hung_up(self) -> None:
        async def flow() -> dict:
            with tempfile.TemporaryDirectory() as tmp:
                logs = CallLogBook(Path(tmp))
                logs.start("CAleft")
                server.hub.start("CAleft").stage = "asking"

                def hang_up(*_args) -> None:
                    server.hub.note(server.hub.get("CAleft"), "failed", "The gym call did not finish.", kind="failed")

                with mock.patch.multiple(server, call_logs=logs, hangup_call=hang_up):
                    await server._finish_caller_session("CAleft", FakeChat())
                return logs.recent()[0].task

        task = asyncio.run(flow())
        self.assertEqual(task["stage"], "stopped")
        self.assertIn("hung up", task["status"])


del CallerLoopTests

if __name__ == "__main__":
    unittest.main()
