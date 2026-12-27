# Architecture (intended)

Status: **Phase 3C live-checked**. Phase 3A and the Phase 3B happy path remain live-checked. Sidecar writes a conversation log when a call ends.  
If implementation diverges, update this file in the same change set.

---

## Goal

A real-time voice agent people can call. The caller stays with Sidecar. Sidecar places an outbound call to a mock company IVR, navigates the menu and a short hold, and reports the outcome on the user call.

---

## Two-call model

```
┌─────────────┐     Conversation Relay      ┌──────────────────┐
│   Caller    │ ◄──────────────────────────► │  Sidecar agent   │
│  (judge)    │     STT / TTS / turns        │  (Gemini + hub)  │
└─────────────┘                              └────────┬─────────┘
                                                      │
                                                      │ outbound call
                                                      │ listen + sendDigits
                                                      ▼
                                             ┌──────────────────┐
                                             │  Mock gym IVR    │
                                             │  /ivr Gather     │
                                             └──────────────────┘
```

1. **User leg:** Natural conversation via Twilio Conversation Relay + Gemini. Turn detection waits for a finished caller sentence. Echo filtering, backchannel ignore, and medium interrupt sensitivity reduce false barge-in. The greeting tells the caller they can talk while Sidecar handles the gym call. Clear cancel requests start the task. A vague gym mention asks for confirmation. The caller can ask for status or stop the gym call. Stop matching covers nearby mishears such as “Stop the Zoom call”, and “don’t hang up” keeps the gym call going with a canned hold reply. The cancellation result is spoken through. Gemini cannot claim a live gym call has stopped, and it cannot invent a person on the mock gym line. If the caller stays silent after Sidecar finishes speaking, Sidecar asks once if they are still there, then hangs up. Speaker events start that silence timer after Sidecar finishes talking.  
2. **Task leg:** Sidecar dials the gym number. The outbound call joins Conversation Relay with no greeting, so it can hear the gym menu. A constrained navigator waits for the full membership menu, or 1.5 seconds after a cut-off menu line, then sends `1`, waits through hold, and reports success. If the gym call never connects within 25 seconds, or the whole gym call exceeds 70 seconds, Sidecar hangs it up and tells the caller they can try again.

Judges must experience a **good user-leg call**. The IVR leg must not replace that conversation.

---

## Components

| Piece | Role | Status |
|---|---|---|
| Twilio Sidecar number | Inbound entry for the caller | Webhook `/twiml` |
| Twilio gym number | Mock company line | Webhook `/ivr` after Phase 2 deploy |
| FastAPI `/twiml` + `/ws` | Caller Conversation Relay | Phase 3C adds signatures, silence re-prompt, and reconnect |
| Gemini chat sessions | Spoken replies on Flash-Lite; retry and backup model | Phase 1 done; Phase 2 injects task status |
| FastAPI `/ivr` | Deterministic gym Gather tree | Phase 2 built; Phase 3C requires a Twilio signature |
| Outbound call + `/twiml/task` + `/ws/task` | Listen to the gym and send DTMF | Phase 3B waits for the full menu; Phase 3C adds reconnect |
| Optional thin web UI | Start outbound / show status | Phase 3 |

**Locked:** Python + FastAPI + Gemini free tier + Conversation Relay.

---

## Gym demo tree

1. Welcome: press 1 for membership, press 2 for billing.  
2. Press 1: short hold, then cancellation confirmed with code four eight two one, then a short pause before hang-up so the gym leg can hear the result.  
3. Press 2 or timeout: return to the menu.

The navigator is constrained. It is not a free-form second chatbot.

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
- Phase 3C validates Twilio webhook and Conversation Relay signatures with the public HTTPS URL Twilio requested. Health and `/` stay unsigned. Local unsigned webhook posts fail while signatures are on.
- Reconnect state stays in memory on this laptop process. A full server restart still loses the live conversation.

---

## Hackathon alignment

| Need | How architecture addresses it |
|---|---|
| Allowed Twilio voice stack | Conversation Relay on the caller leg and the gym task leg |
| Real-time interactive agent | User leg on live call |
| Does real work (Track 1) | Completes the mock gym cancellation on a second call |
| Design (natural call) | Caller stays with Sidecar and can interrupt, ask status, or stop |
| Impact | Consumer hold/menu pain (see evidence doc) |
| Innovation | Live companion call, not a FAQ bot and not a silent IVR bot |
| Demo reliability | Mock IVR |
