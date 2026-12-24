# Decision log

Dated record of choices so we can retrace or reverse them.  
Newest first. Do not delete old entries — mark superseded instead.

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
