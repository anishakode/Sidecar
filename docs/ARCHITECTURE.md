# Architecture (intended)

Status: **Phase 1 user leg live-verified** (v0.1.0). Task leg still design-only.  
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

## Components

| Piece | Role | Status |
|---|---|---|
| Twilio phone number | Inbound entry for judges | Entrant setup |
| FastAPI `/twiml` + `/ws` | Conversation Relay bridge; final prompts, interrupts, CR errors | **Phase 1 done** |
| Gemini chat sessions | Spoken replies on Flash-Lite; one retry, then backup model; history trimmed on interrupt | **Phase 1 done** |
| Outbound call + DTMF tools | Drive the mock IVR | Phase 2 |
| Mock IVR (TwiML / Studio / small app) | Deterministic demo phone tree | Phase 2 |
| Optional thin web UI | Start outbound / show status | Phase 3 |

**Locked:** Python + FastAPI + Gemini free tier + Conversation Relay.

---

## Non-goals (v0)

- Replacing company contact centers (we are not Sierra-for-enterprise).  
- Guaranteeing success against arbitrary live corporate IVRs in the judged demo.  
- Track 2 character / NPC experience.

---

## Security & secrets

- Secrets only in `.env` (never committed). `keys.txt` is gitignored.  
- Provide `.env.example` with empty keys when runtime code lands.  
- Public repo must not contain auth tokens, account SIDs with secrets, or private keys.  
- Phase 1 does not yet validate Twilio webhook or WebSocket signatures. That is required before a public judge dial-in.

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
