# Sidecar

**Hackathon:** [Twilio Voice AI Hackathon](https://twilio.devpost.com/)  
**Track:** Track 1 — The Voice AI Agent  
**Stack:** Python + FastAPI + Twilio Conversation Relay + Google Gemini (free tier)  
**License:** MIT  
**Status:** Phase 3C — live-checked

Sidecar is a **consumer phone helper**. You stay on the line with Sidecar. It places the demo gym call, walks the menu, waits on a short hold, and tells you the result.

> We do **not** claim to be the first “AI that navigates IVR.” B2B products already do that. Sidecar’s wedge is a **live companion call**: the caller stays with Sidecar while Sidecar handles the company line.

---

## How it works (simple)

1. You call Sidecar.  
2. You ask Sidecar to cancel the gym membership, in ordinary words.  
3. Sidecar dials the mock gym, presses the menu, and waits through a short hold.  
4. You stay with Sidecar. You can talk, ask what is happening, or tell it to stop.  
5. Sidecar tells you the result.

**Two conversations:**

- **You ↔ Sidecar** — natural voice (Conversation Relay). This is what judges hear.  
- **Sidecar ↔ mock gym** — a second call. Sidecar listens and sends menu digits. This is the Track 1 “real work.”

The judged path uses a mock gym we control, not a live company line.

---

## Run locally (free tiers)

### Prerequisites

1. Python 3.10+  
2. Free Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey)  
3. Twilio account + **two** voice numbers (hackathon promo credit; trial alone does **not** include Conversation Relay)  
4. Accept the Twilio Voice **AI/ML Features Addendum** in Console  
5. A free tunnel such as [ngrok](https://ngrok.com/) (`ngrok http 8080`)

### Setup

```bash
py -3 -m venv .venv
# Windows PowerShell. If Activate.ps1 is blocked, skip activation and use the
# venv Python directly in the commands below.
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env`:

- `GOOGLE_API_KEY` — Gemini free key  
- `PUBLIC_HOST` — ngrok host only, e.g. `abc123.ngrok-free.app` (no `https://`)  
- `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` — Twilio credentials  
- `TWILIO_FROM_NUMBER` — Sidecar number in E.164 form  
- `MOCK_IVR_NUMBER` — mock gym number in E.164 form  
- `GEMINI_MODEL` — default `gemini-3.5-flash-lite`  
- `GEMINI_FALLBACK_MODEL` — default `gemini-3.1-flash-lite`  
- `TWILIO_VALIDATE_SIGNATURES` — default `true`; live Twilio calls should keep this on

### Run

```bash
ngrok http 8080
# put the ngrok host into PUBLIC_HOST, then:
.\.venv\Scripts\python.exe -m app.main
```

Health check: `http://localhost:8080/health`

### Twilio webhooks

**Sidecar number** → A call comes in:

- Webhook: `https://YOUR_PUBLIC_HOST/twiml`  
- Method: `HTTP POST`

**Gym number** → A call comes in:

- Webhook: `https://YOUR_PUBLIC_HOST/ivr`  
- Method: `HTTP POST`

Call the Sidecar number and ask it to cancel the gym membership. Stay on the line. During the hold, ask what is happening, or say do not hang up. Sidecar should call the gym, narrate the menu and hold, and report the confirmation.

---

## Repo map

| Path | Purpose |
|---|---|
| `app/` | FastAPI, Conversation Relay, Gemini, mock gym, outbound task call |
| `logs/test-calls/` | Local conversation logs written when a call ends |
| `docs/DECISIONS.md` | Dated decisions |
| `docs/ARCHITECTURE.md` | System design |
| `docs/ROADMAP.md` | Phases and status |
| `docs/HACKATHON.md` | Devpost checklist |
| `PROBLEM-EVIDENCE.md` | Hold/IVR problem evidence |
| `.env.example` | Required env vars (no secrets) |
| `CHANGELOG.md` | Version history |
| `LICENSE` | MIT |

---

## Cost policy ($0 spend)

- MIT license (free).  
- Prefer Twilio trial + hackathon **promo credit** (no paid top-ups without approval).  
- Prefer free Gemini + free tunnel for development.  
- **No paid SaaS, hosting, or API spend without explicit approval.**

---

## Working agreement

1. Propose the next slice → wait for approval → build → report.  
2. If something looks wrong, backtrack.  
3. Commit only when the slice is reviewed and approved.  
4. Keep docs and changelog updated.

---

## Current phase

**Phase 3C is live-checked**: signed Twilio traffic still completed the gym cancel, and a silent caller was re-prompted, then hung up.

**Next:** Phase 4 submission pack, after approval.

---

## Disclaimer

This project is for the Twilio Voice AI Hackathon demo. Outbound automation against real company lines can have legal and terms-of-service constraints. The judged demo uses a **mock IVR we control**.
