# Hackathon checklist

Source: [Twilio Voice AI Hackathon on Devpost](https://twilio.devpost.com/)  
Deadline: **January 25, 2027 @ 8:00pm EST** (confirm on Devpost if schedule changes)

Update this file as items complete. Do not mark done until actually done.

---

## Build requirements

| Requirement | Our plan | Status |
|---|---|---|
| Real-time interactive voice AI agent | Sidecar user leg | Phase 1 live call verified 2026-12-24 |
| Conversation Relay **or** Agent Connect **or** Media Streams **or** Elastic SIP | Conversation Relay | Phase 1 wired; Phase 2 adds a task-leg session |
| One track only | Track 1 | Locked |
| Track 1: agent that does real work | Phone task via mock IVR | Phase 2 live-verified, including stop handling |

---

## Submission package

| Item | Status |
|---|---|
| Working voice agent on allowed Twilio stack | Phase 1 live; Phase 2 live-verified, including stop handling |
| Text description (what / who / how Twilio) | Not started |
| Public GitHub/GitLab/Bitbucket repo | Public: https://github.com/anishakode/Sidecar |
| Open-source license visible at top of repo | MIT detected on the public repo |
| Demo video under 3 minutes on YouTube | Not started |
| Live call in video first 10–15 seconds | Not started |
| Testing access: dial-in number or outbound trigger (+ login if any) | Not started |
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
| Technological Implementation | CR + LLM + real tools; non-trivial | Phase 2 live-verified; Phase 3A live-checked; Phase 3B happy path live-checked; Phase 3C live-checked |
| Design | Natural user-leg call; errors handled | Phase 3C live-checked; silence re-prompt and hang-up passed |
| Potential Impact | Evidence-backed hold/menu pain | Evidence ready; mock gym path live-verified |
| Innovation/Idea | Consumer sidecar, not FAQ bot; honest vs B2B IVR tools | Positioning locked |
| Presentation | Clear video + write-up | Not started |

---

## Video reminder (from Devpost)

- Show a live call working in the first 10–15 seconds.  
- Short script before recording.  
- Cut setup, loading, dead air.  
- Team story belongs in the written description, not the video.
