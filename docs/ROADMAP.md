# Roadmap

Last updated: 2026-12-17

| Phase | Name | Status | Gate |
|---|---|---|---|
| 0 | Foundation (name, license, docs, git) | **Done** (v0.0.1) | Approved 2026-12-17 |
| 1 | App scaffold + Conversation Relay hello | Pending proposal | Needs approval |
| 2 | Mock IVR + outbound tools | Pending | Needs approval |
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

## Phase 1 — Hello Sidecar (preview)

Proposed later in detail before build:

- Choose free/trial-friendly runtime (Node or Python).  
- Conversation Relay WebSocket + Twilio number inbound.  
- Agent greets caller and explains what Sidecar can do.  
- No outbound IVR yet.

---

## Phase 2 — Mock IVR + tools (preview)

- Deterministic mock company tree (menus, hold, success path).  
- Tools: dial, listen/transcribe or prompt-match, DTMF, wait, hangup, report.  
- Agent can narrate progress on the user leg.

---

## Phase 3 — Demo path (preview)

- One happy path (e.g. “cancel membership”) end to end.  
- Error handling that still sounds natural.  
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
