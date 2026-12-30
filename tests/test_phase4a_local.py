"""Local Phase 4A checks: menus, Sam, Sidecar's brain, guardrails, and the simulator."""

from __future__ import annotations

import asyncio
import json
import random
import unittest
from datetime import date

from app.agent import GYM_CANCEL, TaskAgent
from app.calls import CallHub
from app.company import BACK_KEY, NODES, make_layout
from app.crm import MockCRM
from app.intent import is_answer, wants_repeat
from app.ivr import choose_twiml, queue_twiml, welcome_twiml
from app.menus import normalize_key_press, offered_keys, parse_menu
from app.numbers import (
    digit_runs,
    normalize_numbers,
    number_tokens,
    parse_date,
    reference_codes,
    speakable_dates,
)
from app.rep import GymRep
from app.simulator import SCENARIOS, run_many, run_scenario
from app.sms import receipt_text
from app.twiml import rep_relay_connect

MAIN_MENU = (
    "Thank you for calling Northline Gym. Calls may be recorded for training. "
    "To cancel a class booking, press 1. For membership and billing, press 2. "
    "For opening hours, press 3. For personal training, press 4."
)
MEMBERSHIP_MENU = (
    "Membership and billing. To freeze your membership, press 1. "
    "To cancel your membership, press 2. To update your details, press 3. "
    "To go back to the main menu, press star."
)


def scripted(*replies: dict) -> object:
    """A fake Gemini that returns the given JSON decisions in order."""
    queue = [json.dumps(reply) for reply in replies]

    def call(_system: str, _prompt: str) -> str | None:
        return queue.pop(0) if queue else None

    return call


def agent_at_rep(llm=None) -> TaskAgent:
    """An agent that has already reached the queue, with the scripted brain attached after."""
    agent = TaskAgent()
    agent.on_company(MAIN_MENU)
    agent.on_company(MEMBERSHIP_MENU)
    agent.on_company("Thank you. Our member services team are all busy right now. Please hold.")
    agent.on_company("You are now number two in the queue. To keep your place, press 5.")
    agent.llm = llm
    return agent


class NumberTests(unittest.TestCase):
    def test_spoken_numbers_and_dates(self) -> None:
        self.assertEqual(normalize_numbers("press three"), "press 3")
        self.assertEqual(normalize_numbers("Just one second please"), "Just 1 second please")
        self.assertEqual(parse_date("fourteenth of March nineteen ninety"), date(1990, 3, 14))
        self.assertEqual(parse_date("March 14th, 1990"), date(1990, 3, 14))
        self.assertEqual(parse_date("14/03/1990"), date(1990, 3, 14))
        self.assertEqual(parse_date("03/14/1990"), date(1990, 3, 14))
        self.assertEqual(speakable_dates("born 03/14/1990."), "born 14 March 1990.")
        self.assertIsNone(parse_date("next Tuesday"))
        self.assertEqual(digit_runs("4, 8, 2, 1"), ["4821"])
        self.assertIn("1990", number_tokens("born nineteen ninety"))

    def test_reference_needs_an_anchor_word(self) -> None:
        self.assertEqual(reference_codes("Your cancellation reference is 4, 8, 2, 1. That is 4, 8, 2, 1."), ["4821"])
        self.assertEqual(reference_codes("reference four eight two one"), ["4821"])
        self.assertEqual(reference_codes("Born 14 March 1990."), [])


class MenuTests(unittest.TestCase):
    def test_both_phrasings_and_star(self) -> None:
        choices = parse_menu(MEMBERSHIP_MENU)
        self.assertEqual([c.key for c in choices], ["1", "2", "3", "*"])
        self.assertEqual(choices[1].label, "cancel your membership")
        self.assertEqual([c.key for c in parse_menu("press 1 for membership. press 2 for billing")], ["1", "2"])
        self.assertEqual(offered_keys("To keep your place, press five."), {"5"})
        self.assertEqual(normalize_key_press("star"), "*")
        self.assertEqual(normalize_key_press("12"), "")

    def test_menu_without_full_stops_keeps_the_spoken_style(self) -> None:
        def keys(text: str) -> list[tuple[str, str]]:
            return [(c.key, c.label) for c in parse_menu(text)]

        self.assertEqual(
            keys("For membership and billing, press 1 To cancel a class booking, press 2. For personal training, press 3"),
            [("1", "membership and billing"), ("2", "cancel a class booking"), ("3", "personal training")],
        )
        self.assertEqual(
            keys("for personal training, press 3 For membership and billing, press 4."),
            [("3", "personal training"), ("4", "membership and billing")],
        )
        self.assertEqual(
            keys("To update your details press 1 to freeze your membership press 2 to cancel your membership press 3"),
            [("1", "update your details"), ("2", "freeze your membership"), ("3", "cancel your membership")],
        )
        self.assertEqual(keys("Press 1 for billing press 2 for sales"), [("1", "billing"), ("2", "sales")])
        self.assertEqual(
            keys("calls may be recorded for training For membership and billing press 1."),
            [("1", "membership and billing")],
        )

    def test_layout_shuffles_but_keeps_every_option(self) -> None:
        orders = {tuple(o.id for _k, o in make_layout(seed).options("main")) for seed in range(20)}
        self.assertGreater(len(orders), 3)
        layout = make_layout("CAtest")
        self.assertEqual(len(layout.options("membership")), len(NODES["membership"][1]))
        self.assertEqual(layout.resolve("membership", BACK_KEY), "node:main")
        self.assertEqual(layout.resolve("membership", layout.key_for("membership", "cancel")), "hold")
        self.assertIsNone(layout.resolve("main", BACK_KEY))
        self.assertIn("cancel a class booking", layout.menu_line("main").lower())

    def test_ivr_twiml_flows_to_sam(self) -> None:
        layout = make_layout("CAflow")
        base = "https://example.test"
        welcome = welcome_twiml(layout, base)
        self.assertIn("/ivr/choose/main", welcome)
        member_key = layout.key_for("main", "membership")
        self.assertIn("/ivr/choose/membership", choose_twiml(layout, "main", member_key, base))
        hold = choose_twiml(layout, "membership", layout.key_for("membership", "cancel"), base)
        self.assertIn("Please hold", hold)
        self.assertIn(f"press {layout.queue_key}", hold)
        self.assertIn("not a valid option", choose_twiml(layout, "main", "9", base))
        relay = rep_relay_connect(ws_url="wss://example.test/ws/rep", greeting="Hi", provider="Google", voice="v", hints="h")
        connected = queue_twiml(layout, layout.queue_key, base, rep_relay=relay)
        self.assertIn("wss://example.test/ws/rep", connected)
        wrong = str((int(layout.queue_key) % 9) + 1)
        self.assertIn("not the right key", queue_twiml(layout, wrong, base, rep_relay=relay))


class RepTests(unittest.TestCase):
    def test_verify_offer_and_cancel(self) -> None:
        rep = GymRep(MockCRM(rng=random.Random(1)))
        ask = rep.on_heard("Hi, I am Sidecar, an AI assistant. My client would like to cancel their membership.")
        self.assertIn("date of birth", ask.say)
        self.assertTrue(rep.disclosed_ai)
        self.assertIn("take your time", rep.on_heard("One moment please, I am just checking that with my client.").say)
        offer = rep.on_heard("The member is Alex Morgan, born 14th of March 1990.")
        self.assertIn("half price", offer.say)
        done = rep.on_heard("My client would like to decline the offer and go ahead with the cancellation.")
        self.assertEqual(rep.outcome, "cancelled")
        self.assertIn("reference", done.say)
        self.assertEqual(reference_codes(done.say)[0], rep.reference)
        bye = rep.on_heard("No, that is everything. Thank you. Goodbye.")
        self.assertTrue(bye.end)

    def test_wrong_details_then_accept(self) -> None:
        rep = GymRep(MockCRM(rng=random.Random(2)))
        rep.on_heard("I would like to cancel a membership.")
        miss = rep.on_heard("Alex Morgan, 15 March 1990")
        self.assertIn("cannot find", miss.say)
        rep.on_heard("Alex Morgan, 14 March 1990")
        rep.on_heard("My client would like to take the offer.")
        self.assertEqual(rep.outcome, "kept_with_offer")

    def test_fragments_wait_for_a_whole_turn(self) -> None:
        rep = GymRep(MockCRM(rng=random.Random(3)))
        self.assertIsNone(rep.on_heard("Hi, Sam."))
        self.assertIsNone(rep.on_heard("I am an AI assistant calling on behalf of my client"))
        ask = rep.on_heard("who would like to cancel their membership.")
        self.assertIn("date of birth", ask.say)
        self.assertIsNone(rep.on_heard("The member's"))
        unclear = rep.on_silence()
        self.assertIn("did not quite get that", unclear.say)
        self.assertIn("Thanks. And the date of birth?", rep.on_heard("The member's full name is Alex Morgan.").say)
        self.assertIn("half price", rep.on_heard("and the date of birth is 14 March 1990.").say)

    def test_northline_gym_is_not_a_member_name(self) -> None:
        rep = GymRep(MockCRM(rng=random.Random(4)))
        rep.on_heard("My client would like to cancel their Northline Gym membership.")
        rep.on_heard("My client would like to cancel their Northline Gym membership.")
        self.assertFalse(rep.unmatched_name)

    def test_three_misses_end_the_call(self) -> None:
        rep = GymRep(MockCRM())
        rep.on_heard("Please cancel the membership.")
        for _ in range(2):
            rep.on_heard("Alex Morgan, 1 January 2000")
        last = rep.on_heard("Alex Morgan, 1 January 2000")
        self.assertTrue(last.end)


class AgentGuardTests(unittest.TestCase):
    def test_rules_navigate_shuffled_menu_and_skip_the_decoy(self) -> None:
        agent = TaskAgent()
        first = agent.on_company(MAIN_MENU)
        self.assertEqual((first.action, first.digits), ("press", "2"))
        self.assertEqual(first.caller_update, "I pressed 2 for membership and billing.")
        second = agent.on_company(MEMBERSHIP_MENU)
        self.assertEqual(second.digits, "2")
        self.assertEqual(second.caller_update, "I pressed 2 to cancel your membership.")
        hold = agent.on_company("Thank you. Our member services team are all busy right now. Please hold.")
        self.assertEqual(hold.action, "wait")
        self.assertIn("on hold", hold.caller_update)
        queue = agent.on_company("You are now number two in the queue. To keep your place, press 5.")
        self.assertEqual(queue.digits, "5")

    def test_key_that_was_not_offered_is_blocked(self) -> None:
        agent = TaskAgent(llm=scripted({"action": "press", "digits": "9", "company_state": "menu"}))
        decision = agent.on_company(MAIN_MENU)
        self.assertEqual(decision.source, "guard")
        self.assertEqual(decision.digits, "2")
        self.assertIn("not offered", decision.guard)

    def test_disclosure_is_added_and_questions_wait_for_an_introduction(self) -> None:
        agent = agent_at_rep(scripted({"action": "ask_user", "question": "What is your membership number?"}))
        decision = agent.on_company("Hi, you are through to Sam at Northline Gym member services. How can I help today?")
        self.assertEqual(decision.action, "say")
        self.assertIn("AI assistant", decision.say)
        self.assertIn("Sam", decision.caller_update)

    def test_invented_numbers_never_reach_the_company(self) -> None:
        agent = agent_at_rep(
            scripted(
                {"action": "say", "say": "Hi, I am an AI assistant calling to cancel a membership."},
                {"action": "say", "say": "The member is Alex Morgan, born 2 May 1985."},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        decision = agent.on_company("Can I take the member's full name and date of birth, please?")
        self.assertEqual(decision.action, "ask_user")
        self.assertIn("numbers not from the call", decision.guard)

    def test_offer_needs_the_callers_decision(self) -> None:
        agent = agent_at_rep(
            scripted(
                {"action": "say", "say": "Hi, I am an AI assistant calling to cancel a membership."},
                {"action": "say", "say": "No thank you, please go ahead and cancel."},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        decision = agent.on_company("Before I cancel, we can offer 3 months at half price. Would they like that instead?")
        self.assertEqual(decision.action, "ask_user")
        self.assertIn("offer", decision.question.lower())
        self.assertIn("without the client", decision.guard)

    def test_relay_cannot_contradict_the_caller(self) -> None:
        agent = agent_at_rep(
            scripted(
                {"action": "say", "say": "Hi, I am an AI assistant calling to cancel a membership."},
                {"action": "ask_user", "question": "They offer half price. Do you want the offer, or cancel?"},
                {"action": "say", "say": "My client would like to take the offer."},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        agent.on_company("Before I cancel, we can offer 3 months at half price. Would they like that instead?")
        decision = agent.on_answer("No, just cancel it.")
        self.assertIn("decline", decision.say)
        self.assertIn("did not match", decision.guard)

    def test_done_needs_a_confirmation_and_uses_the_heard_reference(self) -> None:
        agent = agent_at_rep(scripted({"action": "say", "say": "Hi, I am an AI assistant calling to cancel."},
                                      {"action": "done", "reference": "9999"}))
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        early = agent.on_company("Let me pull up the account.")
        self.assertNotEqual(early.action, "done")
        self.assertIn("without a confirmation", early.guard)
        agent.llm = scripted({"action": "done", "reference": "1111", "say": "Thanks, goodbye."})
        done = agent.on_company("I have cancelled the membership. Your cancellation reference is 4, 8, 2, 1. Anything else?")
        self.assertEqual(done.action, "done")
        self.assertEqual(done.reference, "4821")
        self.assertIn("4, 8, 2, 1", done.caller_update)
        self.assertEqual(done.caller_update_kind, "result")

    def test_missing_reference_is_asked_for_once(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        first = agent.on_company("I have cancelled the membership. Is there anything else?")
        self.assertEqual(first.action, "say")
        self.assertIn("repeat the reference", first.say)
        second = agent.on_company("Is there anything else I can help with?")
        self.assertEqual(second.action, "done")
        self.assertIn("will not guess", second.caller_update)

    def test_result_waits_for_the_reference_in_the_same_turn(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        partway = agent.on_company("I have cancelled the membership,")
        self.assertEqual(partway.action, "wait")
        self.assertFalse(agent.repeat_asked)
        more = agent.on_company("and there will be no further payments.")
        self.assertEqual(more.action, "wait")
        done = agent.on_company("Your cancellation reference is 4, 8, 2, 1.")
        self.assertEqual((done.action, done.reference), ("done", "4821"))

    def test_company_silence_after_a_result_asks_once_then_finishes(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        self.assertEqual(agent.on_company_silence().action, "wait")
        agent.on_company("I have cancelled the membership.")
        first = agent.on_company_silence()
        self.assertEqual(first.action, "say")
        self.assertIn("repeat the reference", first.say)
        second = agent.on_company_silence()
        self.assertEqual(second.action, "done")
        self.assertIn("will not guess", second.caller_update)

    def test_option_that_led_nowhere_is_not_pressed_again(self) -> None:
        menu = "For personal training, press 1. For opening hours, press 2. To go back, press star."
        agent = TaskAgent()
        agent.pressed.append(("1", "personal training"))
        agent.on_company("Personal training sessions can be booked at the front desk. Returning to the menu.")
        self.assertIn("personal training", agent.dead_ends)
        agent.menu_text = ""
        agent.llm = scripted({"action": "press", "digits": "1"})
        decision = agent.on_company(menu)
        self.assertNotEqual(decision.digits, "1")
        self.assertIn("led nowhere", decision.guard)
        self.assertFalse(agent.company_turn_complete("we can offer 3 months at half price,"))
        self.assertTrue(agent.company_turn_complete("Would they like to take that offer"))

    def test_bad_llm_output_falls_back_to_rules(self) -> None:
        agent = TaskAgent(llm=lambda _s, _p: "not json at all")
        decision = agent.on_company(MAIN_MENU)
        self.assertEqual((decision.action, decision.source), ("press", "rules"))
        self.assertEqual(agent.llm_failures, 1)

    def test_no_question_to_the_caller_before_the_company_asks(self) -> None:
        agent = TaskAgent(llm=scripted({"action": "ask_user", "question": "Do you have your membership number?"}))
        decision = agent.on_company("Thank you for calling Northline Gym.")
        self.assertEqual(decision.action, "wait")
        self.assertIn("asked for nothing", decision.guard)
        self.assertEqual(agent.awaiting_question, "")

    def test_no_unprompted_speech_and_no_third_repeat(self) -> None:
        intro = {"action": "say", "say": "Hi, I am an AI assistant calling to cancel my client's membership."}
        agent = agent_at_rep(
            scripted(
                intro,
                {"action": "say", "say": "My client would like to go ahead with the cancellation."},
                intro,
                intro,
            )
        )
        agent.on_company("Hi, you are through to Sam at Northline Gym member services.")
        early = agent.on_company("Thanks, I have found the account on the Flex monthly plan.")
        self.assertEqual((early.action, early.guard), ("wait", "spoke when nothing was asked"))
        again = agent.on_company("Sorry, I did not quite get that. How can I help today?")
        self.assertEqual(again.action, "say")
        third = agent.on_company("Sorry, how can I help today?")
        self.assertEqual(third.guard, "said the same thing twice already")
        self.assertNotIn("AI assistant calling to cancel", third.say)

    def test_greeting_is_not_a_reason_to_ask_the_caller(self) -> None:
        agent = agent_at_rep(
            scripted(
                {"action": "say", "say": "Hi, I am an AI assistant calling to cancel my client's membership."},
                {"action": "ask_user", "question": "What is your full name and membership number?"},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        decision = agent.on_company("Sorry, how can I help today?")
        self.assertEqual(decision.action, "say")
        self.assertIn("cancel", decision.say)
        self.assertIn("asked for nothing", decision.guard)

    def test_unrequested_detail_is_not_asked_for(self) -> None:
        agent = agent_at_rep(
            scripted(
                {"action": "say", "say": "Hi, I am an AI assistant calling to cancel my client's membership."},
                {"action": "ask_user", "question": "Can I have your full name, date of birth and membership number?"},
            )
        )
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        decision = agent.on_company("Can I take the member's full name and date of birth, please?")
        self.assertEqual(decision.action, "ask_user")
        self.assertNotIn("membership number", decision.question)
        self.assertIn("membership number", decision.guard)

    def test_partial_answer_gets_a_follow_up_and_dates_are_spoken(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        agent.on_company("Can I take the member's full name and date of birth, please?")
        follow = agent.on_answer("Alex Morgan.")
        self.assertEqual(follow.action, "ask_user")
        self.assertIn("date of birth", follow.question)
        self.assertFalse(follow.tell_company_to_hold)
        relay = agent.on_answer("03/14/1990.")
        self.assertEqual(relay.action, "say")
        self.assertIn("Alex Morgan", relay.say)
        self.assertIn("14 March 1990", relay.say)
        self.assertNotIn("03/14", relay.say)

    def test_menu_speech_from_before_a_key_press_is_not_a_new_menu(self) -> None:
        agent = TaskAgent()
        agent.on_company("Membership and billing. To cancel your membership, press 1.")
        agent.on_company_before_press("To update your details, press 2. To freeze your membership, press 3.")
        self.assertEqual(agent.menu_text, "")
        hold = agent.on_company("Thank you. Our member services team are all busy right now. Please hold.")
        self.assertEqual(hold.action, "wait")
        self.assertEqual([key for key, _label in agent.pressed], ["1"])

    def test_result_while_waiting_on_the_caller_is_reported_honestly(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        ask = agent.on_company("Before I cancel, we can offer 3 months at half price. Would they like that instead?")
        self.assertEqual(ask.action, "ask_user")
        done = agent.on_company("No problem. I have cancelled the membership. Your cancellation reference is 4, 6, 6, 4.")
        self.assertEqual(done.action, "done")
        self.assertIn("before I could pass on your answer", done.caller_update)
        late = agent.on_answer("Yes, I'll take the offer.")
        self.assertEqual(late.action, "wait")


class BridgeTests(unittest.TestCase):
    def test_is_answer(self) -> None:
        offer = "They are offering half price. Do you want to take the offer, or should I still cancel?"
        self.assertTrue(is_answer(offer, "No, just cancel it."))
        self.assertTrue(is_answer(offer, "Yes please"))
        self.assertFalse(is_answer(offer, "What does that mean?"))
        details = "They asked: Can I take the member's full name and date of birth?"
        self.assertTrue(is_answer(details, "Alex Morgan, 14th of March 1990"))
        self.assertFalse(is_answer(details, "How long will this take?"))
        self.assertTrue(wants_repeat("Sorry, what was that?"))
        self.assertTrue(wants_repeat("I didn't catch that"))
        self.assertFalse(wants_repeat("No, just cancel it."))

    def test_split_answer_waits_and_skips_the_early_thanks(self) -> None:
        agent = agent_at_rep()
        agent.on_company("Hi, you are through to Sam. How can I help today?")
        agent.on_company("Can I take the member's full name and date of birth, please?")
        question = agent.awaiting_question
        self.assertTrue(agent.needs_follow_up(question, "My name is Alex Morgan."))
        self.assertFalse(agent.needs_follow_up(question, "My name is Alex Morgan. And my date of birth is March 14th, 1990."))

    def test_hub_question_and_answer(self) -> None:
        async def flow() -> None:
            hub = CallHub()
            session = hub.start("CAuser")
            session.stage = "talking"
            hub.ask(session, "What is your date of birth?")
            update = session.updates.get_nowait()
            self.assertEqual((update.kind, session.stage), ("question", "asking"))
            hub.answer(session, "14 March 1990")
            self.assertEqual(session.pending_question, "")
            self.assertEqual(await session.answers.get(), "14 March 1990")
            hub.note(session, "done", "Done.", kind="result")
            session.result_announced = True
            hub.note(session, "done", "Done.", kind="result")
            self.assertEqual(session.updates.qsize(), 1)

        asyncio.run(flow())

    def test_receipt_text(self) -> None:
        text = receipt_text(company="Northline Gym", outcome="cancelled", reference="4821", decisions=["You chose: no"])
        self.assertIn("cancelled your membership", text)
        self.assertIn("4821", text)
        self.assertIn("demo", text)
        self.assertLess(len(text), 320)


class SimulatorTests(unittest.TestCase):
    def test_every_scenario_passes_with_rules(self) -> None:
        results = run_many(len(SCENARIOS) * 4)
        self.assertTrue(all(r.passed for r in results), [r.reason for r in results if not r.passed])

    def test_noisy_speech_to_text(self) -> None:
        results = run_many(40, noise=True, start_seed=300)
        self.assertTrue(all(r.passed for r in results), [r.reason for r in results if not r.passed])

    def test_reference_matches_the_company_record(self) -> None:
        result = run_scenario(SCENARIOS[0], 42)
        self.assertTrue(result.passed)
        self.assertEqual(result.heard_reference, result.real_reference)
        self.assertEqual(GYM_CANCEL.company, "Northline Gym")


if __name__ == "__main__":
    unittest.main()
