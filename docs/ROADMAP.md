# Roadmap

Last updated: 2026-12-30

| Phase | Name | Status | Gate |
|---|---|---|---|
| 0 | Foundation (name, license, docs, git) | **Done** (v0.0.1) | Approved 2026-12-17 |
| 1 | App scaffold + Conversation Relay hello | **Done** (v0.1.0) | Approved 2026-12-17 |
| 2 | Mock IVR + outbound tools | **Live-verified, including stop handling** | Approved 2026-12-25 |
| 3 | Natural companion demo path | **Done** (committed `ce33978`) | 3A, 3B, 3C live-checked 2026-12-27 |
| 4 | Sidecar 2.0: live two-call agent | **4A and 4B done and live-verified; 4C in progress** | Plan approved 2026-12-27 |
| 5 | Submission pack (video, Devpost text, judge dial-in) | Pending | After Phase 4 |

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

## Phase 4 — Sidecar 2.0: live two-call agent

Approved on 2026-12-27. Second company: pharmacy prescription refill. Extra: live dashboard. Text receipt: required.

### 4A — The brain and the bridge

- [x] Northline Gym v2: two-level menu, decoy option, keys shuffled per call, back key, queue key, hold
- [x] Sam, the scripted representative: verification against mock records, retention offer, company-issued reference
- [x] Company-call brain: Gemini JSON decisions with code guardrails and a rule-based fallback
- [x] Live bridge: Sidecar asks the caller mid-call, the answer goes back to the company line
- [x] Typed caller updates (progress, question, result); re-ask once if the caller goes quiet on a question
- [x] Text receipt after the result, only claimed if Twilio accepts it
- [x] Text simulator with pass-rate report, rule mode and Gemini mode
- [x] Phone-line emulator with signed Twilio traffic
- [x] Review fixes on 2026-12-30 for offer decisions, starting and stopping calls, guardrails, references, and the receipt (D030)
- [x] Local checks: 89 unit tests; rules pass 400 of 400 simulated calls (300 with speech-to-text noise); Gemini passed 5 of 5 clean simulated calls
- [x] Live check on 2026-12-29: full cancel with the offer declined
- [x] Live check on 2026-12-30: offer accepted, status during hold, and hanging up on request
- [x] Live check: wrong birthday first (2026-12-30, during the 4B retest)
- [x] Live check: text receipt delivered to a UK phone on 2026-12-29
- [x] Commit after review

Live notes: the 14:14 call on 28 December failed because `/twiml/task` crashed when signatures were on (fixed, D028). The 23:54 call on 29 December passed end to end: three correct presses, a split answer joined, the offer declined, reference 8152 matched, and the text delivered. The only issue was that "You can hang up the call" repeated the result instead of ending the call (fixed, D029). The 00:38 call on 30 December passed after the review fixes: "Don't cancel it" kept the membership, reference 5612 matched, the text was delivered, and Sidecar ended the call when asked.

**Exit criteria for 4A:** On a live call, Sidecar gets through a shuffled menu, holds, talks to Sam, asks the caller for details and the offer decision by voice, reports the real reference, and texts a receipt.

### 4B — Proof it generalises

- [x] Riverside Pharmacy: different menu style (say or press), prescription number entry, pickup time question
- [x] Same brain with a second goal, no company-specific code in the brain
- [x] Simulator scenarios for the pharmacy
- [x] Live pharmacy call (2026-12-30, reference 9718, receipt delivered)
- [x] Live split-screen dashboard of both calls (D034), tested with emulated calls
- [x] Live check of the dashboard (2026-12-30): the dashboard worked, but crossed speech with Sam stopped the task before the offer
- [x] Fixes for crossed speech on the company line (D036), tested with emulated calls
- [x] Live retest (2026-12-30): wrong birthday first, then cancelled with reference 4129 and the receipt delivered
- [x] Commit after review

### 4C — Hardening

- [ ] Live test matrix across both companies
- [x] Join a caller's opening request that speech-to-text splits in two, and read a year written as "19 90"
- [x] Smaller 4A issues: the silence goodbye is cut off, the silence prompt after a result is out of date, an interrupted result is not replayed, Sam accepts a wrong first name, and emulator logs are mixed with live ones
- [x] Pin dependency versions and update the hackathon checklist
- [x] Decide judge texting for US phones: skip the text and explain why (D040)
- [x] Decide hosting for the judging window (4–16 Feb 2027): Fly.io (D038)
- [x] Decide judge access: the existing UK number (D039)
- [x] Call limits and closed mock company lines (D041), locally tested
- [x] Deploy to Fly.io and check a live call there (2026-12-30, gym cancellation, reference 9332)
- [ ] Decide on multilingual support once hosting and judge access are settled (D035)

Live notes: the 14:55 call on 30 December was the first hosted call, on `sidecar-akode.fly.dev`. Sidecar got through the shuffled gym menu, held, pressed 6 to keep its place, asked for the member details, corrected a wrong birthday from 15 March to 14 March, declined the offer, reported reference 9332, and the UK text receipt was delivered. After Sam answered, Sidecar still said it was on hold, then corrected itself. Pharmacy, stop, hang-up, silence, closed company lines, and the daily limit have not been checked on Fly.io.

---

## Phase 5 — Submit (preview)

- Public repo + license visible.  
- Devpost text description.  
- Demo video &lt; 3 min (live call in first 10–15s).  
- Judge dial-in number / trigger.  
- Architecture write-up from `docs/ARCHITECTURE.md`.
- Rotate the Twilio Auth Token.

---

## Explicit non-work right now

- No more problem research unless a blocker appears.  
- No paid services without approval.  
- No Track 2 features.
