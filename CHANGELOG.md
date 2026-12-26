# Changelog

All notable changes to Sidecar are documented here.  
Format inspired by [Keep a Changelog](https://keepachangelog.com/).  
Versioning: [Semantic Versioning](https://semver.org/) (MAJOR.MINOR.PATCH).

## [Unreleased]

### Added

- Mock gym phone tree at `/ivr`: membership menu, short hold, and a spoken confirmation.
- Outbound gym call from the Sidecar number, with a second Conversation Relay session that listens and sends menu digits.
- Companion updates on the caller line: start, menu, hold, result, status, and stop.
- Twilio settings in `.env.example`: account credentials plus Sidecar and gym numbers.
- Automatic conversation logs in `logs/test-calls/` when a live call ends.
- Stop matching for misheard phrases such as “Stop the Zoom call”, and a guard so Gemini cannot claim a live gym call has stopped.

### Changed

- Welcome greeting and Gemini prompt now describe the companion gym call.
- Spoken replies may describe the demo gym task, and still cannot claim number lookup or a real outside company call.
- Health check reports Phase 2 and whether gym calling is configured.

### Fixed

- Stop after a finished gym call now says the cancellation is already done.
- Stop during a live gym call is marked stopped before hang-up, so the disconnect is not also reported as a failure.
- A second cancel request after success no longer starts another gym call unless the caller asks to check with the gym again.
- Gym-call timers now belong to one attempt and cannot hang up a later retry.
- The finished result is announced once unless the caller asks for status.
- Spoken progress lines are saved in Gemini memory.
- If the gym listener hears cancellation but not the code, Sidecar reports the known demo confirmation code and does not invent a different one.
- “Don’t hang up” and similar keep-going phrases no longer count as a stop.
- Unclear or unrelated caller words are steered back to a short repeat request.

### Notes

- Phase 2 happy path, the post-fix retest, the automatic hang-up log, and the stop-handling live check were verified on 2026-12-25 and 2026-12-26.
- Twilio signature checks, silence re-prompt, echo filtering, and reconnect remain for the pre-judge hardening pass.

## [0.1.0] — 2026-12-24

### Added

- Python FastAPI app under `app/` for inbound Conversation Relay.
- Gemini free-tier chat sessions (no tools yet).
- Sidecar welcome greeting + voice system prompt.
- `.env.example`, `requirements.txt`, Phase 1 run instructions in README.
- Decisions D009–D013 (Python, Gemini, Google TTS, honest replies, Flash-Lite).

### Changed

- Spoken replies stay within two sentences and cannot claim number lookup, outbound calls, or menu presses.
- Welcome greeting says Sidecar cannot place a company call yet.
- Interrupts trim Gemini history to the words the caller actually heard.
- Partial prompts (`last: false`) are ignored until the caller finishes.
- Conversation Relay `error` messages are logged.
- Gemini runs off the call loop, and a reply is dropped if the caller hangs up or speaks again first.
- Default Gemini model is `gemini-3.5-flash-lite`. A temporary failure retries once, then falls back to `gemini-3.1-flash-lite`.
- `keys.txt` is gitignored. README run commands use the venv Python on Windows.

### Notes

- Live call verified on 2026-12-24.
- No mock IVR / outbound tools yet (Phase 2).
- Twilio signature checks, silence re-prompt, echo filtering, and reconnect remain for the pre-judge hardening pass.

## [0.0.1] — 2026-12-17

### Added

- Project identity: **Sidecar** (Track 1, Twilio Voice AI Hackathon).
- MIT license.
- Foundation docs: `README`, `docs/DECISIONS`, `docs/ARCHITECTURE`, `docs/ROADMAP`, `docs/HACKATHON`.
- Problem evidence file retained for impact narrative.
- `.gitignore` for secrets, dependencies, and local tooling.
- Git repository initialized.

### Notes

- No application runtime code in this version. Phase 1 starts after approval.
