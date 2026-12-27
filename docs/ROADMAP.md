# Roadmap

Last updated: 2026-12-27

| Phase | Name | Status | Gate |
|---|---|---|---|
| 0 | Foundation (name, license, docs, git) | **Done** (v0.0.1) | Approved 2026-12-17 |
| 1 | App scaffold + Conversation Relay hello | **Done** (v0.1.0) | Approved 2026-12-17 |
| 2 | Mock IVR + outbound tools | **Live-verified, including stop handling** | Approved 2026-12-25 |
| 3 | Natural companion demo path | **3C live-checked** | 3A live-checked 2026-12-27; 3B approved 2026-12-27; 3C live-checked 2026-12-27 |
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

## Phase 3 — Natural companion demo path

- [x] 3A: natural greeting, easier cancel start, honest hold conversation
- [x] 3A live check on 2026-12-27: ordinary cancel, status during hold, no invented agent, stop still works
- [x] 3B: caller-leg turn detection, hints already started in 3A, echo filtering, wait for the full gym menu
- [x] 3B live check on 2026-12-27 at 00:28: menu wait, keep-holding, confirmation spoken through
- [x] 3C: signatures, silence re-prompt, reconnect, gym-call time limit
- [x] 3C live check on 2026-12-27 at 00:53 and 00:54: signed gym cancel, then silence re-prompt and hang-up
- Thin status UI optional.

**Exit criteria for 3A:** A caller can start the gym task in ordinary words, stay talking during the hold, and hear an honest status with no invented agent.

Live notes: on the 00:06 call, “Don’t hang up” arrived after the cancellation, and the first result announcement was interrupted. On the 00:08 call, stop landed during the menu announcement rather than the hold.

**Exit criteria for 3B:** The caller can finish a sentence, the confirmation is spoken through, and Sidecar waits for the gym menu before pressing 1.

Live notes: the 00:14 call failed because the gym confirmation never arrived. After D019, the 00:28 call passed. The 00:29 and 00:31 calls ended when the caller hung up during the hold. The 00:32 call stopped the gym call during the hold, and Sidecar stayed with the caller.

**Exit criteria for 3C:** Unsigned Twilio traffic is rejected, a silent caller is re-prompted, a dropped socket can reconnect, and a gym call that runs too long is stopped cleanly.

Live notes: the 00:53 call passed with signatures on. Sidecar heard the cancel request, waited for the gym menu, held, and reported the demo confirmation. The 00:54 call stayed silent, heard “Are you still there?”, then hung up after a second silence. Reconnect and the 70-second gym timeout were not dropped or expired on these live calls.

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
