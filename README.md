# Sidecar

**Hackathon:** [Twilio Voice AI Hackathon](https://twilio.devpost.com/)  
**Track:** Track 1 — The Voice AI Agent  
**Stack (planned):** Twilio Conversation Relay + your LLM  
**License:** MIT  
**Status:** Phase 0 — foundation only (no app code yet)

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
- **Sidecar ↔ company IVR** — outbound tools (DTMF / listen / wait). This is the “real work.”

---

## Repo map

| Path | Purpose |
|---|---|
| `docs/DECISIONS.md` | Dated decisions — why we chose X |
| `docs/ARCHITECTURE.md` | Intended system design |
| `docs/ROADMAP.md` | Phases and status |
| `docs/HACKATHON.md` | Devpost requirements checklist |
| `PROBLEM-EVIDENCE.md` | Evidence for the phone/hold/IVR problem |
| `CHANGELOG.md` | Version history |
| `LICENSE` | MIT |

---

## Cost policy ($0 spend)

- MIT license (free).  
- Prefer Twilio trial + hackathon **promo credit** (no paid top-ups without approval).  
- Prefer free/trial LLM and tunnel tiers for development.  
- **No paid SaaS, hosting, or API spend without explicit approval.**

---

## Working agreement

1. Propose the next slice → wait for approval → build → report.  
2. If something looks wrong, backtrack; do not push forward on a bad assumption.  
3. Commit only when the slice is reviewed and approved as solid.  
4. Keep docs and changelog updated so we can retrace.

---

## Current phase

**Phase 0 complete after this commit:** project name, license, docs, git, evidence file.  

**Next (needs approval):** Phase 1 — app scaffold + Conversation Relay “hello” path. See `docs/ROADMAP.md`.

---

## Disclaimer

This project is for the Twilio Voice AI Hackathon demo. Outbound automation against real company lines can have legal and terms-of-service constraints. The judged demo uses a **mock IVR we control**.
