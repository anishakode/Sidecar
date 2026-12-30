# Sidecar

**Hackathon:** [Twilio Voice AI Hackathon](https://twilio.devpost.com/)  
**Track:** Track 1 — The Voice AI Agent  
**Stack:** Python + FastAPI + Twilio Conversation Relay + Google Gemini (free tier)  
**License:** MIT  
**Status:** Phase 4C — Fly.io hosted; gym call live-checked on 2026-12-30; live test matrix and multilingual decision remain

Sidecar is a **consumer phone helper**. You call Sidecar and stay on the line. Sidecar phones the company on a second call, gets through the menus and the hold, and talks to the representative. Whenever the company needs something only you can answer, such as your date of birth or whether to take a retention offer, Sidecar asks you by voice and passes your answer on. You never speak to the company, and you still make every decision. When it is done, you hear the reference. A UK number also gets a text receipt. For a US or Canadian number, Sidecar skips the text and says so. That skip is locally tested, and it has not been checked on a live US call.

> We do **not** claim to be the first “AI that navigates IVR.” B2B products already do that. Sidecar’s wedge is a **live companion call**: the caller stays with Sidecar while Sidecar handles the company line.

---

## How it works (simple)

1. You call Sidecar and ask it to cancel your gym membership, in ordinary words.  
2. Sidecar dials Northline Gym. The menu keys change on every call and include a decoy, so Sidecar has to read the menu, not replay a path.  
3. Sidecar holds, presses the key to keep its place, and reaches Sam, the gym representative.  
4. Sam asks for your name and date of birth. Sidecar asks you, and passes your answer on.  
5. Sam offers three months at half price. Sidecar asks you, and says exactly what you decided.  
6. Sidecar tells you the outcome and the reference Sam read out, and texts you a receipt.

You can also ask Sidecar to refill your prescription. It then calls Riverside Pharmacy, types in the prescription number you give it, and asks you which pickup time you want.

Throughout, you can ask what is happening or tell Sidecar to stop.

**Two calls:**

- **You ↔ Sidecar** — natural voice (Conversation Relay). This is what judges hear.  
- **Sidecar ↔ Northline Gym or Riverside Pharmacy** — a second call. Gemini decides each move, and code guardrails check every move against what was actually heard. A rule-based brain takes over if Gemini is unavailable.

The judged path uses mock companies we control, not a live company line. Demo member: **Alex Morgan, born 14 March 1990.** Demo prescription number: **482913**.

---

## Run locally (free tiers)

### Prerequisites

1. Python 3.11+ (tested on 3.15)  
2. Free Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey)  
3. Twilio account + **three** voice numbers (two if you only use the gym) (hackathon promo credit; trial alone does **not** include Conversation Relay)  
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
- `MOCK_PHARMACY_NUMBER` — mock pharmacy number in E.164 form  
- `GEMINI_MODEL` — default `gemini-3.5-flash-lite`  
- `GEMINI_FALLBACK_MODEL` — default `gemini-3.1-flash-lite`  
- `TWILIO_VALIDATE_SIGNATURES` — default `true`; live Twilio calls should keep this on
- `AGENT_MODEL` — company-call brain, default `gemini-3.1-flash-lite` (its own free-tier quota)
- `AGENT_USE_GEMINI` — default `true`; `false` uses the rule-based brain only
- `REP_TTS_VOICE` — Sam's voice, default `en-US-Journey-F`
- `GYM_SHUFFLE_MENUS` — default `true`; shuffles both companies' menu keys per call
- `SMS_RECEIPTS` / `SMS_FROM` — text receipt, default on, sent from `Sidecar` (does not reach US numbers)
- `DASHBOARD_TOKEN` — optional fixed dashboard key of 16+ characters; empty makes a new one on each start

### Run

```bash
ngrok http 8080
# put the ngrok host into PUBLIC_HOST, then:
.\.venv\Scripts\python.exe -m app.main
```

Health check: `http://localhost:8080/health`

Live dashboard: open the private link saved in `logs/dashboard-link.txt` when the server starts. It shows both sides of the call as it happens. Keep the link private, because it shows what callers say.

### Twilio webhooks

**Sidecar number** → A call comes in:

- Webhook: `https://YOUR_PUBLIC_HOST/twiml`  
- Method: `HTTP POST`

**Gym number** → A call comes in:

- Webhook: `https://YOUR_PUBLIC_HOST/ivr`  
- Method: `HTTP POST`

Call the Sidecar number and say "Cancel my gym membership." When Sidecar asks for your details, say "Alex Morgan, fourteenth of March 1990." When it asks about the offer, say no to cancel, or yes to take the half-price months. Sidecar should report the reference Sam read out and text it to you.

**Pharmacy number** → A call comes in:

- Webhook: `https://YOUR_PUBLIC_HOST/pharmacy`  
- Method: `HTTP POST`

Say "Refill my prescription." When Sidecar asks for the prescription number, say "4 8 2 9 1 3." When it asks about pickup, choose this afternoon or tomorrow morning.

The gym and pharmacy numbers only answer Sidecar while it is calling them. Other callers are rejected.

### Check without a phone

```bash
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m app.simulator --runs 200 --noise   # rule brain, no API use
.\.venv\Scripts\python.exe -m app.simulator --runs 5 --llm       # Gemini brain, paced for the free tier
.\.venv\Scripts\python.exe -m app.line_emulator --noise --runs 3 --parallel 42   # full calls on emulated phone lines
.\.venv\Scripts\python.exe -m app.line_emulator --noise --brain-delay 1,4       # a slow brain
.\.venv\Scripts\python.exe -m app.line_emulator --llm --parallel 2 --only decline,accept   # Gemini brain
```

The emulator runs the real server and plays the caller, the gym's phone tree, and Sam over fake Conversation Relay sockets. It never calls Twilio. Add `--show-failures --timeline` to see what went wrong in a failed call.

## Host on Fly.io

`Dockerfile` and `fly.toml` run Sidecar on one always-on 256 MB machine in Virginia. Sidecar keeps call state in memory, so never run more than one machine.

1. Create a Fly.io account, add a card for the Free plan, and install `flyctl`.
2. `fly apps create YOUR_APP`
3. Add the values from `.env` as secrets with `fly secrets import --app YOUR_APP --stage`. Leave out `PUBLIC_HOST`, which is filled in as `YOUR_APP.fly.dev`, and set a fixed `DASHBOARD_TOKEN`.
4. `fly deploy --app YOUR_APP --ha=false`
5. Check `https://YOUR_APP.fly.dev/health`, then point the three Twilio webhooks at `YOUR_APP.fly.dev`.

The dashboard is at `https://YOUR_APP.fly.dev/dashboard#YOUR_DASHBOARD_TOKEN`. Call logs on the machine are lost on each deploy.

`fly.toml` turns on the call limits: 10 minutes per call, 2 calls at once, and 10 calls in any 24 hours. The daily count comes from Twilio's call history, so recent test calls count toward it.

This project is hosted at `https://sidecar-akode.fly.dev`. One 256 MB machine is running in Virginia. On 2026-12-30 a live gym cancellation on that server finished: a wrong birthday was corrected, the offer was declined, reference 9332 matched the gym record, and the UK text receipt was delivered. The pharmacy path and the rest of the live test matrix have not been checked on Fly.io yet.

---

## Repo map

| Path | Purpose |
|---|---|
| `app/` | FastAPI, Conversation Relay, Gemini, company-call brain, mock gym, text receipt, simulator |
| `tests/` | Local unit tests |
| `logs/test-calls/` | Local conversation logs written when a call ends |
| `logs/emulator/` | Conversation logs from emulated calls |
| `docs/DECISIONS.md` | Dated decisions |
| `docs/ARCHITECTURE.md` | System design |
| `docs/ROADMAP.md` | Phases and status |
| `docs/HACKATHON.md` | Devpost checklist |
| `PROBLEM-EVIDENCE.md` | Hold/IVR problem evidence |
| `.env.example` | Required env vars (no secrets) |
| `Dockerfile`, `fly.toml` | Hosting on Fly.io |
| `CHANGELOG.md` | Version history |
| `LICENSE` | MIT |

---

## Cost policy ($0 spend)

- MIT license (free).  
- Prefer Twilio trial + hackathon **promo credit** (no paid top-ups without approval).  
- Prefer free Gemini + free tunnel for development.  
- Fly.io Free plan is approved for the hosted demo: one always-on 256 MB machine. Do not scale up or move off the Free plan without approval. Going over the Free plan usage bills the whole month.  
- **No paid SaaS, hosting, or API spend without explicit approval.**

---

## Working agreement

1. Propose the next slice → wait for approval → build → report.  
2. If something looks wrong, backtrack.  
3. Commit only when the slice is reviewed and approved.  
4. Keep docs and changelog updated.

---

## Current phase

**Phase 4A is built**: 89 unit tests pass, and the rule-based brain passes 400 of 400 simulated gym calls (300 with speech-to-text noise). Live phone calls on 2026-12-29 and 2026-12-30 completed a cancellation and an accepted offer, and both delivered the text receipt.

**Phase 4B is built**: Riverside Pharmacy, the shared brain, and the live split-screen dashboard. Live calls on 2026-12-30 booked a pharmacy refill and completed a gym cancellation after a wrong birthday, and both delivered the text receipt.

**Phase 4C is in progress**: the known call issues are fixed, hosting is on Fly.io, and a gym cancellation on that server passed on 2026-12-30. The live test matrix and the multilingual decision remain. Phase 5 is the submission pack.

---

## Disclaimer

This project is for the Twilio Voice AI Hackathon demo. Outbound automation against real company lines can have legal and terms-of-service constraints. The judged demo uses a **mock IVR we control**.
