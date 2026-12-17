# Decision log

Dated record of choices so we can retrace or reverse them.  
Newest first. Do not delete old entries — mark superseded instead.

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
