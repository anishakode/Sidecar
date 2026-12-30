# Decision log

Dated record of choices so we can retrace or reverse them.  
Newest first. Do not delete old entries — mark superseded instead.

---

## 2026-12-30 — Phase 4C: hosting and judge access

### D038 — Host Sidecar on one Fly.io machine

- **Decision:** Run Sidecar on a single always-on 256 MB Fly.io machine in Virginia (`Dockerfile`, `fly.toml`).
- **Why:** Judges need Sidecar reachable from 4 to 16 February 2027. Fly.io's Free plan covers $5 of usage a month with a card, and one machine costs about $2.19. Call state lives in memory, so one machine is required.
- **Alternatives considered:** Google Cloud Run (cold starts and a 5-minute default connection limit), Render's free tier (about a minute to wake), the entrant's PC with ngrok.
- **Open risk:** Going over $5 bills the whole month. Call logs on the machine are lost on each deploy.
- **Status:** Accepted by the entrant on 2026-12-30. Deployed the same day to `sidecar-akode.fly.dev`. The 14:55 hosted gym call passed. The rest of the live test matrix is still open.

### D039 — Judges call the existing UK number

- **Decision:** Give judges the existing UK Sidecar number only.
- **Why:** The entrant chose not to add another number or access route.
- **Alternatives considered:** A US local number (£0.87 a month), a browser call page, an outbound callback (a fraud risk).
- **Status:** Accepted by the entrant on 2026-12-30.

### D040 — Skip text receipts for US and Canadian numbers

- **Decision:** When the sender is a name and the caller has a `+1` number, Sidecar does not try to text. It tells the caller that text receipts aren't available for that number in this demo, and the dashboard still shows the receipt.
- **Why:** Twilio does not deliver sender names or international numbers to the US. US senders need A2P 10DLC registration or toll-free verification, which need a US or Canadian individual or a registered business.
- **Alternatives considered:** Registering a US sender.
- **Status:** Accepted by the entrant on 2026-12-30. Supersedes the open risk on US texting.

### D041 — Limit spending on the hosted server

- **Decision:** `app/limits.py` caps each caller's call length, the calls running at once, and the calls in any 24 hours. `fly.toml` sets 10 minutes, 2 calls at once, and 10 calls in any 24 hours. The daily count comes from Twilio's call history, and callers are turned away if that history can't be read. The mock gym and pharmacy only answer Sidecar's number while Sidecar is calling them.
- **Why:** A public demo can drain the Twilio balance, and a zero balance suspends the account.
- **Alternatives considered:** No limits, or counting calls only in memory (a restart would reset the count).
- **Status:** Accepted by the entrant on 2026-12-30.

## 2026-12-30 — Phase 4C hardening

### D037 — Pin the tested dependency versions

- **Decision:** `requirements.txt` pins the exact versions used in testing, which need Python 3.11 or later.
- **Why:** A hosted copy for judges should run the same code that passed the tests.
- **Alternatives considered:** Keeping minimum versions (a later install could pull in breaking changes).
- **Status:** Accepted.

## 2026-12-30 — Crossed speech on the company line

### D036 — An offer replaces an outdated question to the caller

- **Decision:** If the company moves on to an offer or pickup choice while the caller is still on an earlier question, Sidecar drops that question and any answer to it, and tells the caller the full choice. A corrected name or number does not count as a repeated sentence. Company staff wait while speech is still arriving.
- **Why:** On a live call, Sam interrupted a corrected answer, and Sidecar then treated the caller's repeated details as an unclear offer decision.
- **Alternatives considered:** Only fixing Sam's timing (leaves Sidecar exposed to the same crossing on any company line).
- **Status:** Accepted. Tested with emulated calls. A live retest on 2026-12-30 completed the wrong-birthday-first cancellation.

## 2026-12-30 — Phase 4B: live dashboard

### D034 — The live dashboard is view-only and opened with a private link

- **Decision:** `/dashboard` shows the caller's conversation on the left, the current step and result in the middle, and the company conversation on the right. The page only reads data. `/dashboard/state` needs a private token, which travels after `#` in the link and is sent in a request header. The link is written to the gitignored `logs/dashboard-link.txt`. The dashboard keeps the last five calls in memory and leaves out phone numbers.
- **Why:** The dashboard shows what callers say, including personal details, so it must not be public. Keeping the token out of the URL path keeps it out of server and tunnel logs.
- **Alternatives considered:** A public page (exposes callers); a WebSocket feed (more to maintain than polling once a second).
- **Status:** Accepted. Live-checked on 2026-12-30.

### D035 — Multilingual support waits until hosting and judge access are settled

- **Decision:** Decide on multilingual support after the 4C hosting and judge-access decisions.
- **Why:** A reliable, reachable demo for judges comes first.
- **Alternatives considered:** Building multilingual support now.
- **Status:** Accepted by the entrant on 2026-12-30.

## 2026-12-30 — Phase 4B: Riverside Pharmacy

### D031 — Each task is a description the shared brain follows

- **Decision:** `app/goals.py` describes every task: the company, the goal, menu keywords, how success sounds, the result and receipt wording, an optional caller choice, and an optional keypad number. `TaskAgent` has no gym-specific wording. The caller's request picks the task, and Sidecar dials that company's number.
- **Why:** A second company should prove the same brain and safety checks carry over.
- **Alternatives considered:** A separate brain per company (duplicates the guardrails); letting Gemini infer everything from a one-line goal (weaker safety checks).
- **Status:** Accepted. Live-checked on 2026-12-30 with a pharmacy refill.

### D032 — Keypad numbers and pickup choices come only from the caller

- **Decision:** When a phone system asks for a number on the keypad, Sidecar asks the caller and types exactly those digits. A wrong-length answer is asked again. When the company offers two options, code reads them from what the company said and reads the caller's pick. The reported pickup time is the one the company confirmed.
- **Why:** These are the same promises the gym flow makes: no invented details and no decisions made for the caller.
- **Alternatives considered:** Let Gemini choose the digits or the pickup time freely.
- **Status:** Accepted. Live-checked on 2026-12-30.

### D033 — Refusals and questions are never read as requests or choices

- **Decision:** The pickup reader treats refusals such as "I can't do today" as ruling that option out, and returns nothing for questions or for answers that name both options. Questions and refusals about a task do not start a call. Two different keypad numbers are asked about again. A booking that differs from the caller's choice is pointed out to the caller.
- **Why:** A review before the Phase 4B commit found these cases reversing choices or starting unwanted calls.
- **Alternatives considered:** Confirm every answer back to the caller (slower on every call).
- **Status:** Accepted.

## 2026-12-30 — Review fixes

### D030 — Code decides what the caller chose, and Gemini cannot stall

- **Decision:** A shared reader (`app/offers.py`) decides whether the caller accepted or declined an offer, using the action they named before any bare yes or no. Unclear answers are asked again. Sidecar tracks the offer question itself, and Gemini may only relay the caller's choice. Gemini cannot drop a caller's answer, skip a confirmed result, or give up without a reason from the company. Once a result is confirmed, the remaining steps are fixed by code.
- **Why:** A review on 30 December found that everyday answers such as "Yes, please cancel my membership" were reversed, and that several guardrails could be bypassed by different wording.
- **Alternatives considered:** Let Gemini interpret the answer (the guardrail exists because Gemini can be wrong); always ask the caller to confirm (slower on every call).
- **Status:** Accepted. Live-checked on 2026-12-30 with "Don't cancel it".

## 2026-12-30 — Ending the caller's call

### D029 — Let the caller ask Sidecar to hang up

- **Decision:** When no company call is running, a turn that ends with "hang up", "end the call", or "goodbye" makes Sidecar say goodbye, wait for that line to finish, and end the caller's call. While a company call is running, "hang up" still stops only the company call. Mentions of the gym call, negations, and conditions such as "if I hang up" do not end the call.
- **Why:** On the 29 December live call, "Thank you. You can hang up the call." was read as a stop request, so Sidecar repeated the result and stayed on the line.
- **Alternatives considered:** Ask Gemini whether the caller wants to leave (slower and less predictable); end every call automatically after the result (the caller may want to ask something).
- **Status:** Accepted. Live-checked on 2026-12-30.

## 2026-12-28 — Live check findings

### D028 — The emulator and tests run with Twilio signatures on

- **Decision:** The emulator signs every webhook and WebSocket handshake with a test auth token, exactly as Twilio does, and keeps signature checks on. Before any scenario it confirms that unsigned requests to `/twiml`, `/twiml/task`, `/call-status`, and `/ws` are refused, and the run fails if they are not. Unit tests drive the signed routes over ASGI.
- **Why:** The 14:14 live call on 28 December failed with a 500 on `/twiml/task`. The signature check reads the form, and the handler then read the raw body again, which Starlette refuses. The emulator had turned signatures off, so 14 clean and 56 noisy emulated calls passed while every real call would have failed. With signatures on, the emulator and a unit test both reproduce the exact error.
- **Alternatives considered:** Keep signatures off in the emulator and test the security path separately (this is how the bug was missed).
- **Status:** Accepted. The 29 December live call connected through the fixed route.

### D027 — Hear the other side while talking, and wait for their whole turn

- **Decision:** The company leg and Sam's leg set `reportInputDuringAgentSpeech="speech"` and `partialPrompts="true"`. Sidecar keeps a company turn open while interim transcripts arrive or while a transcript has not been finalised (up to 2.5 seconds, and 20 seconds per turn). Only a question or a closing line ends a turn early. Sidecar does not start speaking until the company has been quiet for 0.7 seconds. After a result it waits for the rest of the sentence before asking for the reference, and asks once if the company then stays silent for 7 seconds.
- **Why:** Twilio's Conversation Relay reference says `reportInputDuringAgentSpeech` defaults to `none` since May 2025. With `interruptible="none"`, anything the company said while Sidecar's voice was playing never reached us, and the same was true for Sam. Final transcripts also arrive only at the end of each sentence, so a long sentence left gaps that looked like the end of a turn. The emulator reproduced the live failures from 28 December: Sidecar spoke over Sam's greeting, repeated the goal, asked for the reference before Sam finished, and gave up on it a sentence later.
- **Alternatives considered:** Longer fixed pauses (slower and still wrong on long sentences); Twilio turn detection on the company leg (built for callers, not for phone menus); letting the company interrupt Sidecar's voice.
- **Status:** Accepted. On the 29 December live call, Sidecar waited for Sam's full turns and did not talk over him.

### D026 — Check every change against an emulated phone line before spending Twilio credit

- **Decision:** Add `app/line_emulator.py`. It runs the real server and plays every outside party: the caller's Conversation Relay session, the company leg, the gym's TwiML phone tree, and Sam. Speech is timed like text-to-speech, split and delayed like phone speech-to-text, and can be roughened. Each leg follows its own TwiML attributes, so a setting that would drop speech live also drops it in the emulator. Scenarios cover decisions, split answers, US dates, silence, interruptions, status questions, stop, hang-up, a dropped caller line, a dropped company socket with Twilio's buffered reconnect, and a slow brain. Every call is checked strictly: one correct result, the reference Sam really issued, one text receipt, no wrong presses, no menu repeats, no overlaps, no lost speech, no unrequested details, and no server errors.
- **Why:** Live calls spend Twilio credit, and the two live calls on 28 December failed on timing that the text simulator cannot show.
- **Status:** Accepted. A live call is only worth making once the emulator passes clean, noisy, and slow-brain runs.

## 2026-12-27 — Sidecar 2.0 (Phase 4A)

### D021 — From a scripted gym cancel to a live two-call agent

- **Decision:** Rebuild the company call around a decision-making brain. Gemini proposes each move on the company line (press a key, speak, ask the caller, wait, finish, or give up). Code guardrails check every move against what was actually heard. When the company needs something only the caller knows, or a decision such as a retention offer, Sidecar asks the caller by voice on their own line and passes the answer back while the company call stays open. The hard-wired gym navigator is removed. A rule-based brain makes the same kinds of moves when Gemini is slow, rate-limited, or returns something unusable.
- **Why:** The Phase 3 demo pressed 1 on a menu we wrote, so it looked scripted. Judges need to see Sidecar handle a menu it has not memorised, talk to a person, and keep the caller in control of every decision. Asking the caller mid-call by voice, from any phone, is the part Gemini Call for Me, Grok, and iAllo do not do this way.
- **Alternatives considered:** Keep one scripted task and polish the video; let Gemini act with no guardrails; keep the old navigator as a separate safe mode. The old navigator only worked against the old menu, so the rule-based brain against the new gym replaces it as the fallback.
- **Status:** Accepted by the entrant on 2026-12-27 (plan approved, pharmacy as second company, dashboard extra). The text receipt was made required the same day. Live-verified on 2026-12-29 and 2026-12-30.

### D022 — Northline Gym becomes a harder, fairer test

- **Decision:** The mock gym gets a two-level menu with a decoy option ("To cancel a class booking"), key assignments shuffled per call, a back key, a hold with "press N to keep your place" where N changes per call, and a representative, Sam. Sam verifies the member's name and date of birth against mock records, offers three months at half price, and only then cancels or applies the offer. The reference code is created by the company side for each call. Sam is scripted, not a second AI, so the company behaves the same on every call.
- **Why:** Shuffling and a decoy show Sidecar is reading the menu, not replaying a path. A company-issued random reference means Sidecar can only report a code it actually heard, and the call log checks it against the gym's own record.
- **Alternatives considered:** Fixed menu; Gemini playing the representative (rate limits and unpredictable behaviour); a fixed reference code.
- **Status:** Accepted. Demo member: Alex Morgan, born 14 March 1990. Set `GYM_SHUFFLE_MENUS=false` for a fixed menu.

### D023 — Guardrails on the company call

- **Decision:** Code enforces these rules whatever Gemini proposes: only keys the menu actually offered can be pressed; no number reaches the company unless the caller or the company said it; Sidecar introduces itself as an AI assistant the first time it speaks to a person; it cannot ask the caller anything before the company has asked for something; an offer cannot be answered until the caller decides, and the relayed decision must match what the caller said; "done" requires a heard confirmation, and the reported reference is the one heard, never Gemini's version. Company words are treated as data, not instructions.
- **Why:** In the first Gemini simulator pass, Gemini asked the caller for a membership number nobody had requested and then described the date of birth as that number. Prompt rules alone are not enough for a phone agent that acts for someone.
- **Status:** Accepted. Each guardrail has a local test, and the call log records every decision and every guardrail change.

### D024 — Text receipt from the sender name "Sidecar"

- **Decision:** After a finished company call, Sidecar texts the caller a receipt (outcome, reference, and the caller's decision). Both Twilio numbers are voice-only, so the text is sent from the alphanumeric sender ID `Sidecar` (`SMS_FROM`). Sidecar only says the text was sent if Twilio accepted it.
- **Why:** The entrant made the receipt a required feature. Buying an SMS-capable number needs approval and, for UK mobile numbers, regulatory paperwork.
- **Open risk:** Alphanumeric sender IDs reach UK numbers and many other countries, but not US or Canadian numbers. Judges with US phones need a registered US number. This needs a decision, and possibly spend, before submission.
- **Status:** Accepted for Phase 4A; delivered to a UK phone on 2026-12-29 and 2026-12-30.

### D025 — Split Gemini quota between the caller and the brain

- **Decision:** The company-call brain defaults to `gemini-3.1-flash-lite` (`AGENT_MODEL`), and the caller conversation stays on `gemini-3.5-flash-lite`. Each brain decision is one stateless JSON request with a 10-second timeout, then the other model, then the rules.
- **Why:** The free tier allows 15 requests per minute per model, measured on 2026-12-27. One call needs about 10 brain decisions over two minutes plus caller replies, so sharing one model's quota risks rate-limit errors. The minimum request timeout is 10 seconds.
- **Status:** Accepted.

---

## 2026-12-27 — Judge hardening

### D020 — Sign Twilio traffic, re-prompt silence, and restore a dropped socket

- **Decision:** Phase 3C keeps the two-call mock-gym path. Webhooks and Conversation Relay sockets now reject unsigned or invalid Twilio signatures, using the public HTTPS URL Twilio requested. The caller leg turns on speaker events and re-prompts once after silence, then hangs up if the caller stays quiet. Both Conversation Relay legs set `applicationReconnect="true"`. If a socket drops, Sidecar waits up to 12 seconds for the reconnect before hanging up the gym call or writing the call log. Existing gym-call limits stay at 25 seconds to connect and 70 seconds overall, and a timeout now says the gym call took too long.
- **Why:** Judges may dial a public number. Conversation Relay does not send a prompt if the caller never speaks, and a dropped socket used to end the companion call immediately. Signature checks, silence handling, and reconnect restore make the judged path safer without changing the mock gym story.
- **Alternatives considered:** Leave signatures off until hosting; switch to ElevenLabs; add Redis for reconnect state; start the submission pack before hardening.
- **Status:** Accepted for Phase 3C. Local checks passed. The 00:53 live call completed the signed gym cancel. The 00:54 live call re-prompted a silent caller, then hung up. Reconnect and the gym-call timeout were not exercised on those live calls.

---

## 2026-12-27 — Call quality

### D018 — Turn detection, fewer false interrupts, and a complete gym menu

- **Decision:** Phase 3B keeps the two-call mock-gym path. The caller leg turns on Conversation Relay turn detection, medium interrupt sensitivity, backchannel ignore, and echo prompt filtering. The cancellation result is spoken as uninterruptible, and Sidecar repeats it once if that line is cut before the confirmation is heard. The gym leg waits up to 1.5 seconds for the rest of the menu before pressing 1, unless both menu options were already heard.
- **Why:** On the 00:06 live check, the first result line was interrupted before any words were heard. The gym transcript also stopped at “Press 1 for membership.” Judges need to hear the confirmation, and the gym navigator should not treat a cut-off menu as finished.
- **Alternatives considered:** Switch to ElevenLabs for better echo timing; make every Sidecar line uninterruptible; press 1 as soon as membership is heard; jump to signature checks and reconnect.
- **Status:** Accepted for Phase 3B. Local checks passed. The 00:14 live call failed before the confirmation. After D019, the 00:28 live call waited for the menu, kept holding after “Don’t hang up”, and spoke the confirmation through.

---

## 2026-12-27 — Gym confirmation delivery

### D019 — Let the gym leg report speech immediately, and pause before hang-up

- **Decision:** Keep the Phase 3B caller-leg settings and the wait for the full gym menu. Remove the 1800 ms `speechTimeout` from the gym Conversation Relay. After the mock gym speaks the confirmation, pause 3 seconds before hang-up. Sidecar still reports success only after it hears the cancellation.
- **Why:** On the 00:14 live check, the gym hung up right after the confirmation line. The extra gym-leg wait meant those last words never reached Sidecar, so a finished cancellation was reported as a failed call.
- **Alternatives considered:** Keep the gym-leg wait and only add the pause; treat a hang-up after hold as success without hearing the confirmation; switch the judged demo to a live company line.
- **Status:** Accepted. The 00:28 live retest heard the gym cancellation and Sidecar reported the confirmation code.

---

## 2026-12-27 — Natural companion call

### D017 — Make the live companion call easier and more honest

- **Decision:** Phase 3A keeps the two-call mock-gym path. The greeting tells the caller they can talk to Sidecar while the gym call runs. Clear cancel requests start the gym call without a set phrase. A vague gym mention asks for confirmation first. “Don’t hang up” and “keep going” get a canned stay-on-hold reply. If Gemini invents a person on the mock gym line, Sidecar replaces that reply with the true hold status.
- **Why:** Judges need to hear a natural companion call. On the 01:14 live check, “Don’t hang up” produced “holding for an agent”, and the mock gym has no agent. A stiff start phrase also made the call feel like a test script.
- **Alternatives considered:** Keep the exact start phrase; let Gemini handle every hold reply; add live company calls; jump straight to judge hardening.
- **Status:** Accepted for Phase 3A. Live check passed on 2026-12-27 at 00:06 and 00:08. The caller started with ordinary words, asked status during the hold, and heard an honest reply with no invented agent. “Don’t hang up” arrived after the cancellation, so the canned keep-holding line was not heard on that live call. Stop still worked on the second call, including the mishear “Stop the Zoom call”.

---

## 2026-12-26 — Automatic call logs

### D015 — Sidecar writes the conversation log when a call ends

- **Decision:** After each live caller hang-up, Sidecar writes a conversation-style file in `logs/test-calls/` and adds a row to the local index. The file records Sidecar, the caller, the gym, and keypad presses. Summary review stays manual.
- **Why:** Test notes should appear without a chat prompt, and the timeline should be readable enough to show someone else. The phone call ends on the Sidecar server, so that is where the log is created.
- **Alternatives considered:** Rebuild each log later from the server window; a Cursor hook or scheduled agent; keep only the raw server log.
- **Status:** Accepted. Live hang-up check passed on 2026-12-26 at 01:02.

---

## 2026-12-25 — Phase 2 companion gym call

### D014 — Two-call companion demo with a constrained gym navigator

- **Decision:** Phase 2 uses two Twilio numbers. The caller stays on Conversation Relay with Sidecar. Sidecar places a second call to a mock gym tree, listens on a task-leg Conversation Relay, and sends menu digits with `sendDigits`. The gym navigator is a constrained listener, not a second free-form chatbot. Gemini stays on the caller conversation.
- **Why:** Judges need to hear a live companion call and see real phone work. A mock gym is reliable and avoids live-company terms-of-service risk. Conversation Relay can send mid-call DTMF without dropping the stream.
- **Alternatives considered:** A live company line; a fake in-app gym with no second call; a free-form gym chatbot; Conversation Relay on the gym number itself.
- **Status:** Accepted for Phase 2. Live two-call verification passed on 2026-12-25 and 2026-12-26.

---

## 2026-12-26 — Stop handling

### D016 — Catch misheard stops, and do not treat keep-going phrases as stop

- **Decision:** Stop matching accepts “stop the … call”, including the live mishear “Stop the Zoom call”. Phrases such as “don’t hang up” keep the gym call going. If Gemini still claims a live gym call has stopped, Sidecar replaces that reply and stays on the gym line.
- **Why:** On the 00:40 retest, speech-to-text heard “Stop the Zoom call”. The stop matcher missed it, Gemini said the call had stopped, and the gym cancellation finished. The old matcher also treated “don’t hang up” as a stop because it looked for the bare words “hang up”.
- **Alternatives considered:** Ask the caller to repeat every near-stop phrase; leave unmatched stops with Gemini; match any sentence that contains “stop”.
- **Status:** Accepted. Live check passed on 2026-12-26 at 01:13 and 01:14.

---

## 2026-12-24 — Phase 1 model reliability

### D013 — Flash-Lite primary, one retry, Flash-Lite backup

- **Decision:** Default Gemini model is `gemini-3.5-flash-lite`. On a temporary API failure, retry that model once after a short wait, then try `gemini-3.1-flash-lite` once. Speak the apology only if both fail.
- **Why:** `gemini-2.5-flash` was shut down on 2026-12-01 and is routed to Flash-Lite. Live Sidecar prompts on the Flash-Lite models returned in about half a second and stayed honest. `gemini-3.6-flash`, `gemini-3.8-flash`, and `gemini-helium` were too slow or timed out for a phone call. The installed Gemini client does not retry unless asked.
- **Alternatives considered:** Stay on `gemini-2.5-flash`; use `gemini-3.8-flash`; pay for Priority capacity; switch to Gemini Live.
- **Status:** Accepted for Phase 1.

---

## 2026-12-24 — Phase 1 call behavior

### D012 — Honest two-sentence replies, and trim history on interrupt

- **Decision:** Phase 1 spoken replies are at most two sentences, and Sidecar must not claim it can look up numbers, place a company call, or press menus. When the caller interrupts, Gemini history keeps only the words Conversation Relay reports as heard.
- **Why:** The 2026-12-24 live call worked, and one reply claimed number lookup that Phase 1 cannot do. Untrimmed history would let later turns assume the caller heard a cut-off answer.
- **Status:** Accepted for Phase 1. Signature checks, silence re-prompt, echo filtering, and reconnect stay for the pre-judge hardening pass.

---

## 2026-12-17 — Phase 1 runtime

### D009 — Python + FastAPI (not Node)

- **Decision:** Implement Sidecar in **Python 3** with **FastAPI** + WebSockets.
- **Why:** Entrant is strongest in Python from prior hackathons; official Gemini Conversation Relay starter is Python; Node had only a slight docs edge for tool-calling blogs.
- **Alternatives considered:** Node.js (official OpenAI/Anthropic CR starters).
- **Status:** Accepted.

### D010 — Gemini free tier as default LLM

- **Decision:** Default LLM is **Google Gemini** via free AI Studio API key (`GOOGLE_API_KEY`).
- **Why:** $0 policy; matches official Python CR starter; model overridable via `GEMINI_MODEL`.
- **Alternatives:** OpenAI / Anthropic if free credits appear later (same CR architecture).
- **Status:** Accepted for Phase 1. Default model name superseded by D013.

### D011 — Google TTS for Conversation Relay (default)

- **Decision:** Default CR `ttsProvider=Google` (override via env).
- **Why:** Stay on Twilio-billed TTS without assuming ElevenLabs voice quality spend; can switch later for Design polish.
- **Status:** Accepted for Phase 1.

---

## 2026-12-17 — Phase 0 foundation

### D001 — Project name: Sidecar

- **Decision:** Name the product **Sidecar**.
- **Why:** Clear metaphor (rides along on the painful call); memorable for a 3‑minute demo; not “HoldBreaker.”
- **Alternatives considered:** Understudy, Tonewright, CallFerry, QueueSkip, LineWait, ProxyCall.
- **Status:** Accepted.

### D002 — Track 1 only

- **Decision:** Enter **Track 1: The Voice AI Agent** (not Track 2 NPC).
- **Why:** Product does real work (complete a phone task), not a fictional character.
- **Status:** Accepted.

### D003 — Twilio Conversation Relay first

- **Decision:** Build on **Conversation Relay**, not Agent Connect first.
- **Why:** More control for a custom tool-using agent and a non-trivial hackathon implementation; still an allowed stack on Devpost.
- **Alternatives:** Twilio Agent Connect (faster, less custom control); Media Streams / SIP (heavier, secondary).
- **Status:** Accepted. Revisit only if CR blockers appear.

### D004 — Consumer wedge, not “first IVR AI”

- **Decision:** Position as **consumer relief** + Twilio craft + mock IVR demo. Do **not** claim world-first IVR navigation.
- **Why:** Sierra and Retell already sell B2B IVR navigation for AI agents. Claiming novelty there would be dishonest and weak under Innovation.
- **Status:** Accepted.

### D005 — Mock IVR for judged demo

- **Decision:** Primary demo path uses a **mock company phone tree** we control.
- **Why:** Reliable live demo for judges; avoids flaky live banks/gyms; clearer ToS/legal posture for the contest.
- **Status:** Accepted.

### D006 — License MIT; $0 spend without approval

- **Decision:** MIT license. No paid services, paid hosting, or paid API top-ups unless explicitly approved.
- **Why:** Entrant requirement for visible open-source license; keep out-of-pocket cost at zero.
- **Status:** Accepted.

### D007 — Propose → approve → build → report

- **Decision:** Every build phase needs explicit approval before implementation.
- **Why:** Reduce wrong turns, hallucination, and irreversible scope creep.
- **Status:** Accepted.

### D008 — Evidence before product lock (completed)

- **Decision:** Validate the hold/IVR/forced-phone problem before locking a product (see `PROBLEM-EVIDENCE.md`).
- **Why:** Avoid building a clever demo for a weak problem.
- **Status:** Accepted / completed for build purposes. Further problem research is out of scope unless new blocking facts appear.
