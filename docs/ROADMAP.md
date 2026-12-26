# Roadmap

Last updated: 2026-12-26

| Phase | Name | Status | Gate |
|---|---|---|---|
| 0 | Foundation (name, license, docs, git) | **Done** (v0.0.1) | Approved 2026-12-17 |
| 1 | App scaffold + Conversation Relay hello | **Done** (v0.1.0) | Approved 2026-12-17 |
| 2 | Mock IVR + outbound tools | **Live-verified, including stop handling** | Approved 2026-12-25 |
| 3 | End-to-end demo path + minimal UI | Pending | Needs approval |
| 4 | Submission pack (video script, Devpost checklist, architecture polish) | Pending | Needs approval |

---

## Phase 0 — Foundation

- [x] Lock name: Sidecar  
- [x] MIT license  
- [x] README, CHANGELOG, decision/architecture/roadmap/hackathon docs  
- [x] Keep problem evidence  
- [x] `.gitignore`  
- [x] Git init + first commit after review  

**Exit criteria:** Recoverable professional skeleton; no runtime code claimed.

---

## Phase 1 — Hello Sidecar

- [x] Runtime: Python + FastAPI  
- [x] Gemini free-tier LLM (no tools yet)  
- [x] Conversation Relay `/twiml` + `/ws`  
- [x] Sidecar greeting + explain-yourself prompt  
- [x] `.env.example` + run docs in README  
- [x] Live call verified by entrant (Twilio + promo + ngrok) on 2026-12-24  
- [x] Review fixes: honest short replies, interrupt trim, partial prompts, CR error logs  
- [x] Flash-Lite model, one retry, and backup model  
- [x] Commit after review  

**Exit criteria:** Dial Sidecar → hear greeting → short natural Q&A about what Sidecar is. No outbound IVR.

---

## Phase 2 — Mock IVR + tools

- [x] Deterministic mock gym tree (menu, short hold, success path)  
- [x] Outbound dial to the gym number  
- [x] Task-leg Conversation Relay: listen and send DTMF  
- [x] Constrained gym navigator  
- [x] Caller stays on the Sidecar line and hears progress  
- [x] Caller can ask status or stop the gym call  
- [x] Live two-call happy path verified on 2026-12-25  
- [x] Extra live tests for status, stop, and same-call retry  
- [x] Fix stop, duplicate result, retry validation, timers, and confirmation-code reporting  
- [x] Live retest after the fix pass  
- [x] Automatic conversation log on hang-up  
- [x] Live check after stop-handling hardening  
- [x] Commit after review  

**Exit criteria:** Caller says “Cancel my gym membership,” stays with Sidecar, and hears the gym result.

---

## Phase 3 — Demo path (preview)

- One happy path end to end, with natural error handling.  
- Thin status UI optional.

---

## Phase 4 — Submit (preview)

- Public repo + license visible.  
- Devpost text description.  
- Demo video &lt; 3 min (live call in first 10–15s).  
- Judge dial-in number / trigger.  
- Optional architecture write-up (can reuse `docs/ARCHITECTURE.md`).

---

## Explicit non-work right now

- No more problem research unless a blocker appears.  
- No paid services without approval.  
- No Track 2 features.
