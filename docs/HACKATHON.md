# Hackathon checklist

Source: [Twilio Voice AI Hackathon on Devpost](https://twilio.devpost.com/)  
Deadline: **January 25, 2027 @ 8:00pm EST** (confirm on Devpost if schedule changes)

Update this file as items complete. Do not mark done until actually done.

---

## Build requirements

| Requirement | Our plan | Status |
|---|---|---|
| Real-time interactive voice AI agent | Sidecar user leg | Live-verified through Phase 4B; hosted gym call live-checked on Fly.io on 2026-12-30 |
| Conversation Relay **or** Agent Connect **or** Media Streams **or** Elastic SIP | Conversation Relay | Used on the caller line, the company line, and each company's staff member |
| One track only | Track 1 | Locked |
| Track 1: agent that does real work | Gym cancellation and pharmacy refill via mock companies | Both live-verified, with text receipts delivered |

---

## Submission package

| Item | Status |
|---|---|
| Working voice agent on allowed Twilio stack | Hosted on Fly.io; gym call live-checked on 2026-12-30; Phase 4C live test matrix still open |
| Text description (what / who / how Twilio) | Not started |
| Public GitHub/GitLab/Bitbucket repo | Public: https://github.com/anishakode/Sidecar. The current source and Fly.io hosting files are on `main` as of 2026-12-30. |
| Open-source license visible at top of repo | MIT detected on the public repo |
| Demo video under 3 minutes on YouTube | Not started |
| Live call in video first 10–15 seconds | Not started |
| Testing access: dial-in number or outbound trigger (+ login if any) | Existing UK Sidecar number points at `sidecar-akode.fly.dev`. A hosted gym call passed on 2026-12-30. |
| Optional architecture write-up | Draft exists in `docs/ARCHITECTURE.md` |

---

## Setup / ops (entrant)

| Item | Status | Notes |
|---|---|---|
| Register on Devpost + agree to rules/privacy | You | Manual |
| Twilio account | You | Prefer trial + promo |
| Request $25 promo by Jan 22, 2027 12:00pm PT | You | Free credit; holiday blackout may delay fulfillment |
| Upgrade / redeem promo (CR may need non-trial capabilities) | You | No paid top-up without approval |
| LLM free/trial credits | Gemini free tier in use | Ask before any paid plan |

---

## Judging criteria (equal weight; Tech tie-break if needed)

| Criterion | How Sidecar aims to score | Status |
|---|---|---|
| Technological Implementation | Three Conversation Relay sessions; Gemini decisions under code guardrails; rule fallback; measured simulator pass rate | Phase 3 live-verified; Phase 4A live-verified 2026-12-29 and 2026-12-30; Phase 4B pharmacy and dashboard live-tested 2026-12-30; hosted gym call on Fly.io live-checked 2026-12-30 |
| Design | Caller stays in a natural call and decides everything by voice; text receipt | Live-checked in Phases 4A and 4B, and on the hosted gym call; UK receipt delivered. The US and Canadian skip is locally tested, not live-checked |
| Potential Impact | Evidence-backed hold/menu pain | Evidence ready; the pharmacy refill shows a second everyday task |
| Innovation/Idea | Live voice questions to the caller while the company call stays open, from any phone | Built in Phase 4A |
| Presentation | Clear video + write-up | Not started |

---

## Video reminder (from Devpost)

- Show a live call working in the first 10–15 seconds.  
- Short script before recording.  
- Cut setup, loading, dead air.  
- Team story belongs in the written description, not the video.
