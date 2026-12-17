# Architecture (intended)

Status: **design only** as of v0.0.1. Implementation starts in Phase 1+.  
If implementation diverges, update this file in the same change set.

---

## Goal

A real-time voice agent people can call. Sidecar understands a task, places an outbound call to a (mock) company IVR, navigates menus/hold, and reports the outcome on the user call.

---

## Two-call model

```
┌─────────────┐     Conversation Relay      ┌──────────────────┐
│   Caller    │ ◄──────────────────────────► │  Sidecar agent   │
│  (judge)    │     STT / TTS / turns        │  (LLM + tools)   │
└─────────────┘                              └────────┬─────────┘
                                                      │
                                                      │ tools:
                                                      │ dial / listen /
                                                      │ DTMF / wait /
                                                      │ summarize
                                                      ▼
                                             ┌──────────────────┐
                                             │  Mock company    │
                                             │  IVR (Twilio)    │
                                             └──────────────────┘
```

1. **User leg (required for judging):** Natural conversation via Twilio Conversation Relay + LLM. Handles interruptions, errors, clear turn-taking.  
2. **Task leg (real work):** Sidecar uses tools to dial the mock IVR, interpret prompts, send DTMF, wait on hold, capture outcome.

Judges must experience a **good user-leg call**. The IVR leg must not replace that conversation.

---

## Planned components (Phase 1+)

| Piece | Role |
|---|---|
| Twilio phone number | Inbound entry for judges |
| Conversation Relay WebSocket app | Bridge STT/TTS turns to our LLM |
| LLM + tool runner | Intent, planning, tool calls, spoken replies |
| Outbound call + media/DTMF tools | Drive the mock IVR |
| Mock IVR (TwiML / Studio / small app) | Deterministic demo phone tree |
| Optional thin web UI | Start outbound / show status (not a substitute for the voice demo) |

Exact frameworks (Node vs Python, LLM vendor) are **not locked** until Phase 1 proposal, so we can stay on free/trial tiers.

---

## Non-goals (v0)

- Replacing company contact centers (we are not Sierra-for-enterprise).  
- Guaranteeing success against arbitrary live corporate IVRs in the judged demo.  
- Track 2 character / NPC experience.

---

## Security & secrets

- Secrets only in `.env` (never committed).  
- Provide `.env.example` with empty keys when runtime code lands.  
- Public repo must not contain auth tokens, account SIDs with secrets, or private keys.

---

## Hackathon alignment

| Need | How architecture addresses it |
|---|---|
| Allowed Twilio voice stack | Conversation Relay |
| Real-time interactive agent | User leg on live call |
| Does real work (Track 1) | Completes a phone task via tools + mock IVR |
| Design (natural call) | User leg is first-class |
| Impact | Consumer hold/menu pain (see evidence doc) |
| Innovation | Consumer sidecar framing + end-to-end task, not FAQ bot |
| Demo reliability | Mock IVR |
