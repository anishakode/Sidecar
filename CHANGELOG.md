# Changelog

All notable changes to Sidecar are documented here.  
Format inspired by [Keep a Changelog](https://keepachangelog.com/).  
Versioning: [Semantic Versioning](https://semver.org/) (MAJOR.MINOR.PATCH).

## [Unreleased]

### Phase 4C — hosted on Fly.io (gym call live-checked 2026-12-30)

#### Changed

- Sidecar is deployed to one always-on 256 MB Fly.io machine at `sidecar-akode.fly.dev`.
- The three Twilio numbers point at that host.
- A live gym cancellation on the hosted server finished on 2026-12-30 at 14:55 UTC: wrong birthday first, then corrected, offer declined, reference 9332 matched, UK text receipt delivered.
- After Sam answered, Sidecar still said it was on hold, then corrected itself. That stale hold line is not fixed yet.
- The pharmacy path, stop and hang-up, silence, closed company lines, and the daily-limit message have not been live-checked on Fly.io yet.
- The public GitHub repo now has the Phase 4C source and Fly.io hosting files. Fly.io is not linked to that repository, so a push does not redeploy the hosted app.

### Phase 4C — hosting preparation (locally tested 2026-12-30)

#### Added

- `Dockerfile`, `.dockerignore`, and `fly.toml` for one always-on Fly.io machine.
- Optional call limits (`app/limits.py`): call length, calls at once, and calls in 24 hours.
- An emulator scenario for a US caller.

#### Changed

- US and Canadian callers are told that text receipts aren't available for their number in this demo.
- The mock gym and pharmacy only answer Sidecar while it is calling them.
- `PUBLIC_HOST` defaults to the Fly.io address when running there.

### Phase 4C — call fixes and project tidy-up (locally tested 2026-12-30)

#### Fixed

- The silence goodbye is spoken in full before Sidecar hangs up.
- The silence prompt after a task fits what happened, and the caller can ask for the reference again.
- An interrupted result is replayed once if the caller did not hear the whole reference.
- Sam rejects a wrong first name.
- An opening request split in two by speech-to-text is joined.
- Years written as "19 90" are read as 1990.

#### Changed

- Emulated call logs go to `logs/emulator/`.
- Dependencies are pinned to the tested versions. Python 3.11 or later is required.
- The hackathon checklist is up to date.

### Phase 4B — live dashboard (live-tested 2026-12-30)

#### Added

- View-only live dashboard (`/dashboard`, `app/dashboard.py`, `app/dashboard.html`) showing the caller's conversation, the current step, and the company conversation side by side.
- Key presses, safety-check corrections, the open question, the result and reference, and the text receipt status on the dashboard.
- A picker for the last five calls.
- New optional setting: `DASHBOARD_TOKEN`. The private link is saved in `logs/dashboard-link.txt`.
- Emulator scenarios for a long corrected answer and for an offer that overtakes an open question.

#### Fixed

- Sam and Priya no longer interrupt while Sidecar is still speaking, and join speech that follows right after an interruption.
- A corrected name or birthday is no longer treated as a repeat of the earlier wrong one.
- When the company moves on to an offer or pickup choice while another question is open, Sidecar drops the old question and tells the caller the full choice.
- After rejected details, Sidecar asks for the corrected details instead of a yes or no.
- The dashboard says the caller hung up when a call ends before the task finishes.

### Phase 4B — Riverside Pharmacy and a shared brain (live-tested 2026-12-30)

#### Added

- Riverside Pharmacy (`app/pharmacy.py`, `/pharmacy`, `/ws/pharmacist`): a shuffled "Say or press" menu, keypad entry of a prescription number, and Priya, a scripted pharmacist who asks for a pickup time.
- Task descriptions (`app/goals.py`) for the gym cancellation and the pharmacy refill.
- Keypad entry of a number the caller gives, and choices between options the company offers.
- "Refill my prescription" on the same Sidecar number dials the pharmacy.
- Pharmacy scenarios in the simulator and the phone-line emulator, and `--company` on the simulator.
- New setting: `MOCK_PHARMACY_NUMBER`.

#### Changed

- The brain, caller prompts, and text receipt take their company wording from the task description.
- After one task finishes, the caller can start the other company's task on the same call.

#### Fixed

- A "still there?" from the company that crosses with the caller's answer no longer makes Sidecar repeat that answer.
- Fewer back-to-back updates on the pharmacy call: no separate acknowledgement before typing the number, and no hold announcement for the short connection to the pharmacist.
- Pickup choices understand refusals such as "I can't do today", and unclear answers or questions are asked again.
- Questions and refusals such as "Did you cancel my gym membership?" or "Cancel my prescription refill" no longer start a call.
- Two different prescription numbers are asked about again, and a repeated or "oh"-prefixed number is accepted.
- Sidecar ends the task when the pharmacy hangs up after the last wrong number.
- A booking that differs from the caller's choice is pointed out, and stray commas no longer lose the pickup time.
- A finished task is not offered again on the same call.

### Phase 4A — live two-call agent (live-verified 2026-12-29 and 2026-12-30)

#### Added

- Company-call brain (`app/agent.py`): Gemini JSON decisions to press, speak, ask the caller, wait, finish, or give up, with a rule-based fallback.
- Guardrails: only offered keys, no invented numbers, AI disclosure to people, no premature caller questions, caller decides offers, relayed decisions must match the caller, and results only from a heard confirmation and reference.
- Live bridge: Sidecar asks the caller by voice while the company call stays open, and passes the answer back.
- Northline Gym v2: two-level menu with a decoy, keys shuffled per call, back key, hold with a changing queue key, and Sam, a scripted representative with mock member records, a retention offer, and a company-issued reference.
- Text receipt after the result, sent from the alphanumeric sender `Sidecar`.
- Text simulator with a pass-rate report (`python -m app.simulator`), rule mode and Gemini mode, with optional speech-to-text noise.
- Spoken number, date, and reference parsing (`app/numbers.py`) and menu parsing (`app/menus.py`).
- Call logs record every decision, guardrail change, question, answer, reference check, and text receipt.
- New settings: `AGENT_MODEL`, `AGENT_USE_GEMINI`, `REP_TTS_VOICE`, `GYM_SHUFFLE_MENUS`, `SMS_RECEIPTS`, `SMS_FROM`.
- Phone-line emulator (`python -m app.line_emulator`): runs the real server against fake Twilio legs with timed, fragmented, noisy speech, interim transcripts, a socket drop, caller barge-in, and an optional slow brain. Each call is checked strictly; nothing touches Twilio. Every webhook and WebSocket handshake is signed like Twilio's, and the run fails if unsigned requests are not refused.
- Signed-webhook tests (`tests/test_phase4a_signed_local.py`) drive `/twiml/task` and `/call-status` through the real signature check.
- When no gym call is running, the caller can say "hang up", "end the call", or "goodbye" and Sidecar ends the call.
- The caller can say "what was that?" while a question is open and hears the question again.
- The Gemini brain asks a backup model if the main one has not answered within 3 seconds.

#### Changed

- Greeting says Sidecar will ask the caller if the gym needs anything.
- Caller updates are typed as progress, question, or result. A quiet caller is re-asked an open question once.
- Company-call limit raised from 70 to 300 seconds, plus a Twilio time limit of 360 seconds.
- The caller chat only mentions a person on the gym line when the task note says one has answered.
- The company leg and Sam's leg now receive speech while their own voice is playing (`reportInputDuringAgentSpeech="speech"`) and get interim transcripts (`partialPrompts="true"`).
- Sidecar waits for the company's whole turn: interim transcripts keep the turn open, only questions and closings end it early, and it does not start talking while the company is mid-sentence.
- After a result, Sidecar waits for the rest of the sentence before asking for the reference, and asks once if the company then goes quiet for 7 seconds.
- A split answer from the caller is given a little longer, and the caller no longer hears "passing that on" just before a follow-up question.
- An option that led back to the menu is not pressed again, and a weak match is no longer pressed just because a back key exists.

#### Fixed

- Offer answers are read by meaning, so "Yes, please cancel my membership" cancels and "Don't cancel it" keeps the membership. The offer check no longer depends on the word "offer" in the question, and Gemini cannot answer an offer itself.
- Sam no longer cancels when told to "go ahead with the offer".
- "Don't cancel my membership" and "No, don't do it" no longer start a gym call. After a failure, only a clear yes straight after the retry offer starts another call.
- "Stop", "Stop it", "Cancel the gym call", and "End the gym call" stop a running gym call. "Never mind" and "cancel that" while answering a question are treated as part of the answer.
- A question is no longer asked after the caller has stopped the gym call.
- Gemini can no longer drop the caller's answer, ignore a confirmed result, or give up on a call that can go on. A stalled turn is picked up after 7 seconds of silence.
- Invented names, single-digit days, and answers given before the caller supplied details are blocked. Unrequested questions about email, address, phone, payment, or passwords are blocked.
- The AI introduction is always spoken, including when a guardrail replaces Gemini's first words.
- A reference heard twice in a row is read once, two different references are asked for again, and the reference is only asked for once. "Has not been cancelled" is no longer a result. A reference the gym never issued is logged as a mismatch.
- The caller chat has a time limit, and gym updates and stop requests are handled while it is thinking.
- Dates such as "14th of March in 1990" are understood, and "I don't know" is no longer passed to the gym.
- The text receipt fits in one message. Sidecar checks delivery and only mentions a reference in the text when there is one.
- Menu parsing when speech-to-text drops full stops: "for training, press 3 For billing, press 4" no longer gives key 3 the wrong label, and the intro's "recorded for training" no longer joins the first option.
- Sam talking over Sidecar, and Sidecar talking over Sam's greeting, offer, and reference.
- `/twiml/task` now reads the request body, so the socket closes cleanly instead of with a reset.
- `/twiml/task` returned 500 ("Stream consumed") on every live call, because it read the raw body after the signature check had already read the form. It now reads the cached form. The 14:14 live call on 28 December failed this way.
- If the gym call ends before Sidecar joins it, the caller hears at once that it dropped, instead of 25 seconds of silence and "took too long".
- A late status from an earlier gym call can no longer fail a newer attempt.
- A trailing comma in the spoken offer question.
- "That is already done. Done." no longer says done twice.

#### Removed

- The hard-wired gym navigator and the fixed "four eight two one" confirmation.

### Added

- Phase 3C judge hardening: Twilio signature checks on webhooks and Conversation Relay sockets, a silence re-prompt, and reconnect restore for a dropped call socket.
- Phase 3B call quality: caller-leg turn detection, echo prompt filtering, backchannel ignore, and a short wait for the full gym menu.
- The gym confirmation is spoken through, and Sidecar repeats it once if that line is cut before the code is heard.
- Phase 3A natural companion call: ordinary cancel requests, a confirmation question for vague gym mentions, and canned keep-going replies during the hold.
- Caller-leg speech hints for the gym task, status, stop, and keep-going phrases.
- A guard so Gemini cannot invent an agent or representative on the mock gym line.
- Mock gym phone tree at `/ivr`: membership menu, short hold, and a spoken confirmation.
- Outbound gym call from the Sidecar number, with a second Conversation Relay session that listens and sends menu digits.
- Companion updates on the caller line: start, menu, hold, result, status, and stop.
- Twilio settings in `.env.example`: account credentials plus Sidecar and gym numbers.
- Automatic conversation logs in `logs/test-calls/` when a live call ends.
- Stop matching for misheard phrases such as “Stop the Zoom call”, and a guard so Gemini cannot claim a live gym call has stopped.

### Changed

- Welcome greeting now tells the caller they can talk to Sidecar while the gym call runs.
- Hold, start, and retry lines are shorter and more natural.
- Welcome greeting and Gemini prompt now describe the companion gym call.
- Spoken replies may describe the demo gym task, and still cannot claim number lookup or a real outside company call.
- Health check reports the current phase, whether gym calling is configured, and whether Twilio signatures are on.
- Gym-call timeouts now tell the caller the gym call took too long and that they can try again.

### Fixed

- The gym leg no longer waits 1800 ms before sending speech, and the mock gym pauses after the confirmation so Sidecar can hear the result before hang-up.
- Stop after a finished gym call now says the cancellation is already done.
- Stop during a live gym call is marked stopped before hang-up, so the disconnect is not also reported as a failure.
- A second cancel request after success no longer starts another gym call unless the caller asks to check with the gym again.
- Gym-call timers now belong to one attempt and cannot hang up a later retry.
- The finished result is announced once unless the caller asks for status.
- Spoken progress lines are saved in Gemini memory.
- If the gym listener hears cancellation but not the code, Sidecar reports the known demo confirmation code and does not invent a different one.
- “Don’t hang up” and similar keep-going phrases no longer count as a stop.
- Unclear or unrelated caller words are steered back to a short repeat request.

### Notes

- Phase 2 happy path, the post-fix retest, the automatic hang-up log, and the stop-handling live check were verified on 2026-12-25 and 2026-12-26.
- Phase 3A local checks passed. The live companion-call check passed on 2026-12-27: ordinary cancel start, honest status during the hold, and no invented agent. “Don’t hang up” on that call arrived after the cancellation. The first result line was interrupted, and stop on the second call landed during the menu.
- Phase 3B local checks passed. The 00:14 live call failed because the confirmation was not delivered before hang-up. After the D019 fix, the 00:28 live call passed: menu wait, keep-holding, and the confirmation spoken through. The 00:32 live call stopped the gym call during the hold, and Sidecar stayed with the caller.
- Phase 4A: the 23:54 live call on 2026-12-29 completed the full cancel with the offer declined, reported the matching reference, and delivered the text receipt. After the review fixes, the 00:38 live call on 2026-12-30 accepted the offer with "Don't cancel it", delivered the receipt, and ended the call on request. A wrong birthday has only been checked in the emulator.
- Phase 3C local checks passed. The 00:53 live call completed the signed gym cancel. The 00:54 live call re-prompted a silent caller, then hung up. Reconnect and the gym-call timeout were not exercised on those live calls.

## [0.1.0] — 2026-12-24

### Added

- Python FastAPI app under `app/` for inbound Conversation Relay.
- Gemini free-tier chat sessions (no tools yet).
- Sidecar welcome greeting + voice system prompt.
- `.env.example`, `requirements.txt`, Phase 1 run instructions in README.
- Decisions D009–D013 (Python, Gemini, Google TTS, honest replies, Flash-Lite).

### Changed

- Spoken replies stay within two sentences and cannot claim number lookup, outbound calls, or menu presses.
- Welcome greeting says Sidecar cannot place a company call yet.
- Interrupts trim Gemini history to the words the caller actually heard.
- Partial prompts (`last: false`) are ignored until the caller finishes.
- Conversation Relay `error` messages are logged.
- Gemini runs off the call loop, and a reply is dropped if the caller hangs up or speaks again first.
- Default Gemini model is `gemini-3.5-flash-lite`. A temporary failure retries once, then falls back to `gemini-3.1-flash-lite`.
- `keys.txt` is gitignored. README run commands use the venv Python on Windows.

### Notes

- Live call verified on 2026-12-24.
- No mock IVR / outbound tools yet (Phase 2).
- Twilio signature checks, silence re-prompt, echo filtering, and reconnect remain for the pre-judge hardening pass.

## [0.0.1] — 2026-12-17

### Added

- Project identity: **Sidecar** (Track 1, Twilio Voice AI Hackathon).
- MIT license.
- Foundation docs: `README`, `docs/DECISIONS`, `docs/ARCHITECTURE`, `docs/ROADMAP`, `docs/HACKATHON`.
- Problem evidence file retained for impact narrative.
- `.gitignore` for secrets, dependencies, and local tooling.
- Git repository initialized.

### Notes

- No application runtime code in this version. Phase 1 starts after approval.
