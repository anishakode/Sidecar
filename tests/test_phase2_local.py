"""Local Phase 2 checks that do not place a live Twilio call."""

from __future__ import annotations

import unittest

import tempfile
from pathlib import Path

from app.call_log import CallLogBook
from app.calls import CallHub
from app.intent import wants_gym_cancel, wants_recheck, wants_status, wants_stop_task
from app.ivr import menu_twiml, welcome_twiml
from app.navigator import GymNavigator
from app.speech import claims_live_task_stopped, normalize_spoken


class Phase2LocalTests(unittest.TestCase):
    def test_intents(self) -> None:
        self.assertTrue(wants_gym_cancel("Cancel my gym membership"))
        self.assertTrue(wants_gym_cancel("Please cancel the gym"))
        self.assertFalse(wants_gym_cancel("What can you do?"))
        self.assertTrue(wants_status("What is happening?"))
        self.assertTrue(wants_stop_task("Please stop the gym call"))
        self.assertTrue(wants_stop_task("Stop the Zoom call"))
        self.assertTrue(wants_stop_task("Stop the call"))
        self.assertTrue(wants_stop_task("Hang up"))
        self.assertFalse(wants_stop_task("Don't hang up"))
        self.assertFalse(wants_stop_task("Please don't hang up"))
        self.assertFalse(wants_stop_task("Do not hang up"))
        self.assertFalse(wants_stop_task("Don't stop the gym call"))
        self.assertFalse(wants_stop_task("Cancel my gym membership"))
        self.assertFalse(wants_stop_task("What can you do?"))
        self.assertTrue(wants_recheck("Please check with the gym again"))
        self.assertFalse(wants_recheck("Cancel my gym membership"))

    def test_ivr_tree(self) -> None:
        xml = welcome_twiml("https://example.test/ivr/menu", "https://example.test/ivr")
        self.assertIn("Press 1 for membership", xml)
        self.assertIn("https://example.test/ivr/menu", xml)
        ok = menu_twiml("1", "https://example.test/ivr")
        self.assertIn("Please hold", ok)
        self.assertIn("four eight two one", ok)
        self.assertIn('Pause length="10"', ok)
        billing = menu_twiml("2", "https://example.test/ivr")
        self.assertIn("Billing is not available", billing)
        self.assertIn("Redirect", menu_twiml("", "https://example.test/ivr"))

    def test_navigator_happy_path(self) -> None:
        nav = GymNavigator()
        menu = nav.on_prompt("Press 1 for membership. Press 2 for billing.")
        self.assertEqual(menu.digits, "1")
        self.assertEqual(menu.spoken_to_user, "menu")
        hold = nav.on_prompt("Please hold while we cancel the membership.")
        self.assertEqual(hold.stage, "holding")
        done = nav.on_prompt(
            "Your membership is cancelled. Your confirmation code is four eight two one."
        )
        self.assertTrue(done.done)
        self.assertTrue(nav.heard_confirmation_code)

        partial = GymNavigator()
        heard_cancel_only = partial.on_prompt("Your membership is canceled.")
        self.assertTrue(heard_cancel_only.done)
        self.assertFalse(partial.heard_confirmation_code)

    def test_retry_keeps_cancellation_and_new_attempt(self) -> None:
        hub = CallHub()
        first = hub.start("CAuser")
        hub.note(first, "done", "done")
        self.assertTrue(first.cancellation_complete)
        second = hub.start("CAuser")
        self.assertEqual(second.attempt, 2)
        self.assertTrue(second.cancellation_complete)
        self.assertFalse(first.active)

    def test_speech_blocks_number_lookup(self) -> None:
        spoken = normalize_spoken("I can look up your phone number for any gym.")
        self.assertIn("demo gym", spoken.lower())
        self.assertTrue(claims_live_task_stopped("I have stopped the call."))
        self.assertTrue(claims_live_task_stopped("I stopped the gym call."))
        self.assertFalse(
            claims_live_task_stopped("The gym cancelled the membership.")
        )

    def test_call_log_writes_conversation_on_hangup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            book = CallLogBook(Path(tmp))
            log = book.start("CAtest")
            log.you("Cancel my gym membership.")
            log.heard_cancel = True
            log.sidecar(
                "I will call the demo gym now and stay with you. "
                "You can ask me what is happening, or tell me to stop."
            )
            log.mark_gym_call()
            log.gym("Thank you for calling Northline Gym. Press 1 for membership.")
            log.sidecar_to_gym("Pressed 1.")
            log.gym("Your membership is canceled.")
            log.gym_finished = True
            log.sidecar(
                "The gym cancelled the membership. "
                "The demo confirmation code is four eight two one."
            )
            path = book.finish("CAtest")
            self.assertIsNotNone(path)
            text = path.read_text(encoding="utf-8")
            self.assertIn("## Conversation", text)
            self.assertIn("**", text)
            self.assertIn("— You**", text)
            self.assertIn("Cancel my gym membership.", text)
            self.assertIn("— Gym**", text)
            self.assertIn("— Sidecar to gym**", text)
            self.assertIn("Hung up.", text)
            self.assertNotIn("TWILIO_AUTH_TOKEN", text)
            index = (Path(tmp) / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn(path.name, index)
            self.assertIn("Cancel gym membership", index)
            again = book.finish("CAtest")
            self.assertIsNone(again)


if __name__ == "__main__":
    unittest.main()
