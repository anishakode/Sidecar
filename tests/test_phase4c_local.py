"""Phase 4C hardening of the caller line, Sam, and date reading."""

from __future__ import annotations

import asyncio
import unittest
from datetime import date
from unittest import mock

import app.main as server
from app.crm import MockCRM
from app.intent import wants_result_again
from app.numbers import parse_date, speakable_dates
from app.prompts import SILENCE_AFTER_RESULT, SILENCE_AFTER_TASK, SILENCE_GOODBYE, SILENCE_PROMPT, TASK_SMS_SENT, TASK_START_SPOKEN
from app.rep import GymRep
from test_phase4a_caller_loop_local import CallerLoopTests, FakeSocket, SlowChat

RESULT = "Done. Northline Gym cancelled your membership. The reference is 4, 1, 2, 9."


def finished_session(socket: FakeSocket):
    session = server.hub.start("CAloop")
    session.agent.result_reference = "4129"
    session.result_line = RESULT
    server.hub.note(session, "done", RESULT, kind="result")
    socket.push(type="info", name="agentSpeaking", value="off")
    return session


class CallerLineTests(unittest.TestCase):
    run_call = CallerLoopTests.run_call

    def test_silence_goodbye_is_spoken_in_full(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            socket.push(type="info", name="agentSpeaking", value="off")
            await socket.wait_for(SILENCE_PROMPT)
            socket.push(type="info", name="agentSpeaking", value="on")
            socket.push(type="info", name="agentSpeaking", value="off")
            await socket.wait_for(SILENCE_GOODBYE)
            socket.push(type="info", name="agentSpeaking", value="on")
            await asyncio.sleep(0.3)
            self.assertNotIn("end", [m["type"] for m in socket.sent])
            socket.push(type="info", name="agentSpeaking", value="off")
            await asyncio.sleep(server.GOODBYE_TAIL_SECONDS + 0.2)
            self.assertEqual(socket.sent[-1]["type"], "end")

        with mock.patch.object(server, "SILENCE_SECONDS", 0.1):
            self.run_call(body)

    def test_silence_prompt_fits_the_finished_task(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            finished_session(socket)
            await socket.wait_for(SILENCE_AFTER_RESULT)
            socket.say("Repeat the reference.")
            await asyncio.sleep(0.2)
            self.assertEqual(socket.spoken().count(RESULT), 2)

        with mock.patch.object(server, "SILENCE_SECONDS", 0.3):
            self.run_call(body)

    def test_silence_prompt_after_a_failed_task(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            session = server.hub.start("CAloop")
            server.hub.note(session, "failed", "The gym call did not finish.", kind="failed")
            socket.push(type="info", name="agentSpeaking", value="off")
            await socket.wait_for(SILENCE_AFTER_TASK)

        with mock.patch.object(server, "SILENCE_SECONDS", 0.1):
            self.run_call(body)

    def test_interrupted_result_is_replayed_once(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            session = finished_session(socket)
            server.hub.tell(session, TASK_SMS_SENT)
            await socket.wait_for(TASK_SMS_SENT)
            cut = "Done. Northline Gym cancelled your membership. The reference is 4"
            socket.push(type="interrupt", utteranceUntilInterrupt=cut)
            await asyncio.sleep(0.1)
            socket.push(type="interrupt", utteranceUntilInterrupt=cut)
            await asyncio.sleep(0.1)
            self.assertEqual(socket.spoken().count(RESULT), 2)

        self.run_call(body)

    def test_fully_heard_result_is_not_replayed(self) -> None:
        async def body(socket: FakeSocket, _chat: SlowChat) -> None:
            finished_session(socket)
            await socket.wait_for(RESULT)
            socket.push(type="interrupt", utteranceUntilInterrupt=RESULT.rstrip("."))
            await asyncio.sleep(0.1)
            self.assertEqual(socket.spoken().count(RESULT), 1)

        self.run_call(body)

    def test_split_opening_request_is_joined(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            socket.say("Cancel my")
            await asyncio.sleep(0.1)
            socket.say("gym membership.")
            await asyncio.sleep(0.1)
            chat.release.set()
            await socket.wait_for(TASK_START_SPOKEN)

        self.run_call(body)

    def test_separate_sentences_are_not_joined(self) -> None:
        async def body(socket: FakeSocket, chat: SlowChat) -> None:
            chat.release.set()
            socket.say("Cancel my.")
            await socket.wait_for("Slow chat reply.")
            socket.say("gym membership.")
            await asyncio.sleep(0.2)
            self.assertNotIn(TASK_START_SPOKEN, socket.spoken())

        self.run_call(body)

    def test_result_again_wording(self) -> None:
        for text in ("Repeat the reference.", "What was the reference?", "Say that again.", "The reference number again please"):
            self.assertTrue(wants_result_again(text), text)
        self.assertFalse(wants_result_again("Thanks for the help."))


class MemberAndDateTests(unittest.TestCase):
    def test_wrong_first_name_is_rejected(self) -> None:
        rep = GymRep(MockCRM())
        rep.on_heard("Please cancel the membership.")
        self.assertIn("cannot find", rep.on_heard("The member's name is Jordan Morgan, born 14 March 1990.").say)
        self.assertIn("half price", rep.on_heard("Sorry, Alex Morgan, 14 March 1990.").say)

    def test_surname_alone_still_works(self) -> None:
        rep = GymRep(MockCRM())
        rep.on_heard("Please cancel the membership.")
        self.assertIn("half price", rep.on_heard("The surname is Morgan, born 14 March 1990.").say)

    def test_split_years(self) -> None:
        expected = date(1990, 3, 14)
        for text in ("the 4th 14th of March 19 90.", "14th March 19 90.", "March 14, 19-90"):
            self.assertEqual(parse_date(text), expected, text)
        self.assertEqual(speakable_dates("Born 14 March 19 90."), "Born 14 March 1990.")
        self.assertEqual(speakable_dates("Call 19 90"), "Call 19 90")


del CallerLoopTests

if __name__ == "__main__":
    unittest.main()
