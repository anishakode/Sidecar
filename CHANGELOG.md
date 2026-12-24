# Changelog

All notable changes to Sidecar are documented here.  
Format inspired by [Keep a Changelog](https://keepachangelog.com/).  
Versioning: [Semantic Versioning](https://semver.org/) (MAJOR.MINOR.PATCH).

## [Unreleased]

- (nothing yet)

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
