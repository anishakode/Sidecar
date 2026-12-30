"""Regression checks from the 30 December review."""

from __future__ import annotations

import json
import unittest
from datetime import date

from app.agent import TaskAgent
from app.crm import MockCRM
from app.intent import is_answer, wants_gym_cancel, wants_gym_help, wants_retry, wants_stop_task, wants_yes
from app.numbers import parse_date, reference_codes
from app.offers import ACCEPT, DECLINE, offer_choice
from app.rep import GymRep
from app.sms import SMS_LIMIT, receipt_text

GREET = "Hi, you are through to Sam at Northline Gym member services. How can I help today?"
ASK = "Can I take the member's full name and date of birth, please?"
OFFER = (
    "Thanks. I have found Alex's account on the flex monthly plan at £25 a month. "
    "Before I cancel, we can offer 3 months at 0.5 price, so £12.50 a month. "
    "Would they like to take that offer, or shall I go ahead and cancel?"
)
RESULT = "I have cancelled the membership. Your cancellation reference is 8 1 5 2. Is there anything else I can help with?"
TAKE = "My client would like to take the offer."
CANCEL = "My client would like to decline the offer and go ahead with the cancellation."


def gemini(**reply: str):
    return lambda _system, _prompt: json.dumps({"company_state": "person", **reply})


def introduced() -> TaskAgent:
    agent = TaskAgent()
    agent.on_company(GREET)
    return agent


def verified() -> TaskAgent:
    agent = introduced()
    agent.on_company(ASK)
    agent.on_answer("Alex Morgan, 14 March 1990")
    return agent


class OfferTests(unittest.TestCase):
    def test_everyday_answers(self) -> None:
        cases = {
            "Yes, please cancel my membership.": DECLINE,
            "Okay, cancel.": DECLINE,
            "I want to cancel.": DECLINE,
            "Cancel.": DECLINE,
            "No.": DECLINE,
            "Never mind, just cancel it.": DECLINE,
            "I don't want the offer.": DECLINE,
            "Don't cancel it.": ACCEPT,
            "I don't want to cancel.": ACCEPT,
            "No problem, I'll take the offer.": ACCEPT,
            "No, I'll take the offer.": ACCEPT,
            "Yes please.": ACCEPT,
            "I'd rather keep it.": ACCEPT,
            "I'll take the offer instead of cancelling.": ACCEPT,
            "Hmm, what does that mean?": "",
            "I'm not sure.": "",
            "Take the offer and cancel it.": "",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(offer_choice(text), expected)

    def test_guard_keeps_a_correct_gemini_relay(self) -> None:
        agent = verified()
        agent.on_company(OFFER)
        agent.llm = gemini(action="say", say=CANCEL)
        decision = agent.on_answer("Yes, please cancel my membership.")
        self.assertEqual((decision.say, decision.guard), (CANCEL, ""))

    def test_offer_question_without_the_word_offer(self) -> None:
        agent = verified()
        agent.llm = gemini(action="ask_user", question="They can give you three months at half price. Do you want that?")
        question = agent.on_company(OFFER).question
        self.assertTrue(agent.is_offer_question(question))
        self.assertTrue(is_answer(question, "Yes", offer=True))
        agent.llm = gemini(action="say", say=TAKE)
        decision = agent.on_answer("No, just cancel it.")
        self.assertEqual(decision.say, CANCEL)
        self.assertEqual(agent.offer_answer, "No, just cancel it.")

    def test_gemini_cannot_decide_the_offer(self) -> None:
        for say in ("My client would like to keep their membership.", "My client is not interested.", "Thanks."):
            with self.subTest(say=say):
                agent = verified()
                agent.llm = gemini(action="say", say=say)
                self.assertEqual(agent.on_company(OFFER).action, "ask_user")

    def test_fallback_offer_question_keeps_the_price(self) -> None:
        question = verified().on_company(OFFER).question
        self.assertIn("half price", question)
        self.assertIn("£12.50", question)

    def test_sam_reads_relayed_decisions(self) -> None:
        for said, outcome in (
            ("My client would like to go ahead with the offer.", "kept_with_offer"),
            ("My client does not want to cancel.", "kept_with_offer"),
            (CANCEL, "cancelled"),
            (TAKE, "kept_with_offer"),
        ):
            with self.subTest(said=said):
                rep = GymRep(MockCRM())
                rep.on_heard("I want to cancel.")
                rep.on_heard("Alex Morgan, 14 March 1990")
                rep.on_heard(said)
                self.assertEqual(rep.outcome, outcome)

    def test_company_reasking_gets_the_same_decision(self) -> None:
        agent = verified()
        agent.on_company(OFFER)
        agent.on_answer("No, just cancel it.")
        again = agent.on_company("Sorry, would they like the half price offer, or should I cancel the membership?")
        self.assertEqual(again.say, CANCEL)

    def test_unclear_decision_is_asked_again(self) -> None:
        agent = verified()
        question = agent.on_company(OFFER).question
        self.assertTrue(agent.needs_follow_up(question, "Hmm."))
        self.assertEqual(agent.on_answer("Hmm.").action, "ask_user")
        self.assertFalse(agent.offer_decided)


class IntentTests(unittest.TestCase):
    def test_negated_cancel_does_not_start(self) -> None:
        for text in ("Don't cancel my membership.", "I don't want to cancel my gym membership."):
            with self.subTest(text=text):
                self.assertFalse(wants_gym_cancel(text))
                self.assertFalse(wants_gym_help(text))
        self.assertTrue(wants_gym_cancel("I don't use it, so please cancel my gym membership."))

    def test_no_is_never_yes(self) -> None:
        for text in ("No, don't do it.", "No, do not do that.", "Don't do it."):
            with self.subTest(text=text):
                self.assertFalse(wants_yes(text))
        self.assertTrue(wants_yes("Yes, do it."))

    def test_retry_needs_a_clear_yes(self) -> None:
        self.assertTrue(wants_retry("Yes please."))
        self.assertTrue(wants_retry("Try again."))
        self.assertFalse(wants_retry("Yes, I know that was a long wait for nothing."))

    def test_stop_phrases(self) -> None:
        for text in ("Stop.", "Stop it.", "Cancel the gym call.", "End the gym call.", "Please stop now."):
            with self.subTest(text=text):
                self.assertTrue(wants_stop_task(text))
        for text in ("Don't stop.", "Don't end the call.", "Stop my membership.", "Cancel my gym membership."):
            with self.subTest(text=text):
                self.assertFalse(wants_stop_task(text))
        self.assertFalse(wants_gym_cancel("Cancel the gym call."))

    def test_answer_words_are_not_a_stop(self) -> None:
        self.assertFalse(wants_stop_task("Never mind, just cancel it.", answering=True))
        self.assertFalse(wants_stop_task("Cancel that.", answering=True))
        self.assertTrue(wants_stop_task("Stop the gym call.", answering=True))


class GuardTests(unittest.TestCase):
    def test_gemini_cannot_stall_or_abandon(self) -> None:
        agent = verified()
        agent.llm = gemini(action="fail", note="x")
        self.assertEqual(agent.on_company(OFFER).action, "ask_user")
        agent.llm = gemini(action="wait")
        self.assertEqual(agent.on_answer("No, just cancel it.").say, CANCEL)
        self.assertEqual(agent.on_company(RESULT).action, "done")

        agent = verified()
        agent.llm = gemini(action="wait")
        self.assertEqual(agent.on_company(OFFER).action, "ask_user")

    def test_silence_recovers_a_stalled_turn(self) -> None:
        agent = introduced()
        agent.llm = gemini(action="wait")
        self.assertEqual(agent.on_company(ASK).action, "wait")
        self.assertEqual(agent.on_company_silence().action, "ask_user")

    def test_invented_details_are_blocked(self) -> None:
        for say in ("The member is John Smith.", "The date of birth is 5 May.", "The member is Alex Morgan."):
            with self.subTest(say=say):
                agent = introduced()
                agent.llm = gemini(action="say", say=say)
                self.assertEqual(agent.on_company(ASK).action, "ask_user")
        agent = introduced()
        agent.on_company(ASK)
        agent.llm = gemini(action="say", say="The full name is John Smith and the date of birth is 14 March 1990.")
        self.assertIn("Alex Morgan", agent.on_answer("Alex Morgan, 14 March 1990").say)

    def test_a_real_relay_passes(self) -> None:
        agent = introduced()
        agent.on_company(ASK)
        say = "The full name is Alex Morgan and the date of birth is 14 March 1990."
        agent.llm = gemini(action="say", say=say)
        self.assertEqual(agent.on_answer("The full name is Alex Morgan. And the date of birth is 03/14/1990.").say, say)

    def test_unrequested_email_is_blocked(self) -> None:
        agent = introduced()
        agent.llm = gemini(action="ask_user", question="What is your email address?")
        self.assertNotIn("email", agent.on_company(ASK).question)

    def test_disclosure_survives_a_replacement(self) -> None:
        agent = TaskAgent(llm=gemini(action="say", say="Hi, I am calling about account 12345."))
        decision = agent.on_company(GREET)
        self.assertIn("AI assistant", decision.say)
        self.assertTrue(agent.disclosed)

    def test_non_answers_are_not_relayed(self) -> None:
        agent = introduced()
        agent.on_company(ASK)
        self.assertEqual(agent.on_answer("I don't know.").action, "ask_user")
        relay = agent.on_answer("Alex Morgan, 14 March 1990")
        self.assertEqual(relay.action, "say")
        self.assertNotIn("know", relay.say)


class ResultTests(unittest.TestCase):
    def test_doubled_reference(self) -> None:
        self.assertEqual(reference_codes("Your reference is 8152. 8152."), ["8152"])
        self.assertEqual(reference_codes("Your reference is 8 1 5 2, 8 1 5 2."), ["8152"])

    def test_conflicting_references_are_asked_again(self) -> None:
        agent = verified()
        decision = agent.on_company("I have cancelled the membership. Your reference is 8152. That is 8162. Anything else?")
        self.assertEqual(decision.action, "say")
        self.assertEqual(agent.result_reference, "")
        self.assertEqual(agent.on_company("Of course. The reference is 8152. That is 8152.").reference, "8152")

    def test_reference_is_asked_for_once_in_any_wording(self) -> None:
        agent = verified()
        agent.llm = gemini(action="say", say="Could you repeat that reference for me?")
        self.assertEqual(agent.on_company("I have cancelled the membership. Anything else?").action, "say")
        self.assertEqual(agent.on_company("Is there anything else I can help with today?").action, "done")

    def test_negated_outcome_is_not_a_result(self) -> None:
        agent = verified()
        agent.on_company("Your membership has not been cancelled.")
        self.assertEqual(agent.result_outcome, "")
        agent.on_company("No problem. I have canceled the membership.")
        self.assertEqual(agent.result_outcome, "cancelled")

    def test_date_with_in(self) -> None:
        self.assertEqual(parse_date("born on the 14th of March in 1990"), date(1990, 3, 14))
        self.assertEqual(parse_date("March 14th in 1990"), date(1990, 3, 14))

    def test_receipt_fits_one_message(self) -> None:
        text = receipt_text(
            company="Northline Gym",
            outcome="kept_with_offer",
            reference="1234",
            decisions=["You chose: " + "Yes, I'll take the offer please. " * 4],
        )
        self.assertLessEqual(len(text), SMS_LIMIT)
        self.assertIn("1234", text)


if __name__ == "__main__":
    unittest.main()
