# Decision log

Dated record of choices so we can retrace or reverse them.  
Newest first. Do not delete old entries — mark superseded instead.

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
