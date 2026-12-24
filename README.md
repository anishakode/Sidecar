# Sidecar

**Hackathon:** [Twilio Voice AI Hackathon](https://twilio.devpost.com/)  
**Track:** Track 1 — The Voice AI Agent  
**Stack:** Python + FastAPI + Twilio Conversation Relay + Google Gemini (free tier)  
**License:** MIT  
**Status:** Phase 1 — inbound “hello Sidecar” path (no outbound IVR yet)

Sidecar is a **consumer phone helper**. You talk to Sidecar in plain language. It places the painful company call for you, navigates menus and hold, and reports back — so you do not sit on the line.

> We do **not** claim to be the first “AI that navigates IVR.” B2B products already do that. Sidecar’s wedge is **relief for everyday people**, shown live with Twilio Conversation Relay and a reliable mock phone tree for demos.

---

## How it works (simple)

1. You call Sidecar (or start a call from the app).  
2. You say the task (“Cancel my gym membership”).  
3. Sidecar dials the company line, walks the menu, waits if needed.  
4. Sidecar tells you the result — or brings you in only when a human is ready.

**Two conversations:**

- **You ↔ Sidecar** — natural voice (Conversation Relay). This is what judges hear.  
- **Sidecar ↔ company IVR** — outbound tools (DTMF / listen / wait). This is the “real work” (Phase 2+).

**Phase 1 today:** only the user leg — Sidecar greets you and explains itself.

---

## Phase 1 — run locally (free tiers)

### Prerequisites

1. Python 3.10+  
2. Free Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey)  
3. Twilio account + number (use hackathon **$25 promo** — trial alone does **not** include Conversation Relay; request form is on the [Resources](https://twilio.devpost.com/resources) tab)  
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
- `GEMINI_MODEL` — default `gemini-3.5-flash-lite`  
- `GEMINI_FALLBACK_MODEL` — default `gemini-3.1-flash-lite`

### Run

```bash
ngrok http 8080
# put the ngrok host into PUBLIC_HOST, then:
.\.venv\Scripts\python.exe -m app.main
```

Health check: `http://localhost:8080/health`

### Twilio webhook

In Console → Phone Numbers → your number → **A call comes in**:

- Webhook: `https://YOUR_PUBLIC_HOST/twiml`  
- Method: `HTTP POST`

Call the number. Sidecar should greet you and answer questions about what it does.

---

## Repo map

| Path | Purpose |
|---|---|
| `app/` | Phase 1 FastAPI + Conversation Relay + Gemini |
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

**Phase 1 complete (v0.1.0):** inbound Conversation Relay + Gemini hello path. Sidecar still only talks and explains.  

**Next (needs approval):** Phase 2 — mock IVR + outbound dial/DTMF tools.

---

## Disclaimer

This project is for the Twilio Voice AI Hackathon demo. Outbound automation against real company lines can have legal and terms-of-service constraints. The judged demo uses a **mock IVR we control**.
