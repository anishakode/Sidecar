"""Caller goodbye and already-done wording, from the 29 December live call."""

from __future__ import annotations

import unittest

from app.calls import TaskSession
from app.intent import wants_end_call, wants_stop_task
from app.main import _already_done_line


class GoodbyeTests(unittest.TestCase):
    def test_requests_to_end_the_call(self) -> None:
        for text in (
            "Thank you. You can hang up the call.",
            "Hang up.",
            "Can you hang up?",
            "Please end the call.",
            "End this call now.",
            "Goodbye.",
            "That's all, thanks. Bye.",
            "Okay, bye bye.",
        ):
            with self.subTest(text=text):
                self.assertTrue(wants_end_call(text))

    def test_other_mentions_do_not_end_the_call(self) -> None:
        for text in (
            "Don't hang up.",
            "Please do not hang up.",
            "What happens if I hang up?",
            "Did they hang up?",
            "Before you hang up.",
            "Hang up the gym call.",
            "Stop the gym call.",
            "Hang up after you tell me the reference.",
            "Cancel my gym membership and then hang up.",
            "What's happening? Goodbye.",
            "Thank you.",
            "",
        ):
            with self.subTest(text=text):
                self.assertFalse(wants_end_call(text))

    def test_hang_up_still_stops_a_running_gym_call(self) -> None:
        self.assertTrue(wants_stop_task("Hang up."))

    def test_already_done_says_done_once(self) -> None:
        session = TaskSession(user_call_sid="CAuser")
        session.result_line = "Done. Northline Gym cancelled your membership. The reference is 8, 1, 5, 2."
        line = _already_done_line(session)
        self.assertTrue(line.startswith("That is already done. Northline Gym cancelled your membership."))
        self.assertEqual(line.lower().count("done"), 1)
        self.assertIn("8, 1, 5, 2", line)


if __name__ == "__main__":
    unittest.main()
