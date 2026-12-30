# Architecture

Status: **Phase 4A live-verified on 2026-12-29 and 2026-12-30. Phase 4B pharmacy and live dashboard live-tested on 2026-12-30. Phase 4C hosted on Fly.io; gym call live-checked on 2026-12-30.** Phase 3 (signatures, silence handling, reconnect) is unchanged underneath.  
If implementation diverges, update this file in the same change set.

---

## Goal

A real-time voice agent people can call. The caller stays with Sidecar. Sidecar phones a mock company on a second call, gets through its menus and hold, talks to its representative, and asks the caller by voice whenever the company needs something only the caller can give. The caller makes every decision without ever speaking to the company.

---

## Three conversations, two phone calls

```
┌─────────────┐  Conversation Relay  ┌───────────────────────┐
│   Caller    │ ◄──────────────────► │  Sidecar caller line  │
│  (judge)    │   /ws, Gemini chat   │  updates, questions   │
└─────────────┘                      └──────────┬────────────┘
                                                │ CallHub: updates ↑  answers ↓
                                     ┌──────────▼────────────┐
                                     │ Sidecar company line  │
                                     │ /ws/task + TaskAgent  │
                                     │ Gemini JSON + guards  │
                                     └──────────┬────────────┘
                                                │ outbound call: DTMF + speech
                                     ┌──────────▼────────────┐
                                     │ Gym or Pharmacy number│
                                     │ /ivr or /pharmacy     │
                                     │ menus, then Sam or    │
                                     │ Priya (scripted)      │
                                     └───────────────────────┘
```

1. **Caller line (`/ws`).** Conversation Relay with turn detection, echo filtering, speaker events, and reconnect. Gemini chat answers free conversation. Updates from the company call arrive as typed messages: `progress` (spoken normally), `question` (spoken, and the caller's next answer is passed on), and `result` (spoken uninterruptibly, once). If the caller goes quiet on a question, Sidecar re-asks once. Stop and status always work, including while a question is open. A caller's answer is held until they stop talking, so an answer given in two parts is passed on whole. When no company call is running, "hang up", "end the call", or "goodbye" makes Sidecar say goodbye and end the caller's call.
2. **Company line (`/ws/task`).** Sidecar's outbound call. It receives company speech even while Sidecar is talking, plus interim transcripts. Speech is buffered until the turn is over: 1.5 seconds in menus, 0.9 seconds after a question or closing, and 2.2 seconds mid-turn, up to 20 seconds. `TaskAgent` then decides the next move, and Sidecar waits for 0.7 seconds of quiet before speaking. Key presses go out as `sendDigits`; speech goes out as text for TTS. When Sidecar asks the caller something, it tells the company "One moment please, I am just checking that with my client." A "still there?" that arrives while Sidecar is passing on the caller's answer is ignored.
3. **Company side (`/ivr`, `/ws/rep`).** The gym number's own webhooks: a TwiML phone tree with per-call shuffled keys, then a Conversation Relay session where Sam, a scripted representative, verifies the member, makes an offer, and issues a reference. Riverside Pharmacy works the same way on `/pharmacy` and `/ws/pharmacist`.

---

## The company-call brain (`app/agent.py`)

Every task is a `Goal` in `app/goals.py`: company, goal, menu keywords, how success sounds, result and receipt wording, an optional caller choice, and an optional keypad number. The caller's request picks the goal, and the same brain and guardrails run it.

Each decision is one stateless Gemini request (`app/agent_llm.py`) with the goal, the caller's answers, any open offer, the keys offered since the last press, and the call transcript. Gemini returns JSON: `press`, `say`, `ask_user`, `wait`, `done`, or `fail`.

Guardrails then check the move against what was actually heard:

| Rule | What code does |
|---|---|
| Only offered keys | A key that the current menu did not offer is replaced by the rule-based choice, or a wait |
| No repeated dead ends | An option that led back to the menu is not pressed again |
| No invented details | Speech containing a number or name the caller or company never said, or details the caller has not given, is replaced |
| No stalling | Gemini cannot drop a caller's answer, skip a confirmed result, or give up without cause |
| AI disclosure | The first words to a person always say Sidecar is an AI assistant |
| No premature questions | Sidecar cannot ask the caller anything before the company asks for something |
| Caller decides offers | Any speech while an offer is open becomes a question to the caller. An offer that arrives during an earlier question replaces that question |
| Corrected details | A corrected name or number is not a repeat, and rejected details are asked for again in a way that invites a correction |
| Decision matches the caller | Code reads the caller's choice (`app/offers.py`), asks again if it is unclear, and replaces relayed speech that says anything else |
| Keypad numbers | A number typed for the phone system is exactly the digits the caller gave |
| Honest result | `done` needs a heard confirmation; the reported reference is the one heard, and a missing reference is asked for once, never guessed |

If Gemini errors, times out, is rate-limited, or returns bad JSON, the rule-based brain decides. Hold messages and "are you still there" while waiting on the caller skip Gemini entirely.

---

## Northline Gym (`app/company.py`, `app/ivr.py`, `app/rep.py`, `app/crm.py`)

1. Welcome, then a main menu: opening hours, cancel a class booking (decoy), membership and billing, personal training. Keys are shuffled per call.
2. Membership menu: update details, freeze, cancel membership, star to go back. Shuffled per call.
3. Hold, then "To keep your place, press N", where N changes per call. No press ends the call.
4. Sam: asks for the member's full name and date of birth, checks them against mock records (three misses end the call), offers three months at half price, then cancels or applies the offer and reads a random reference twice.

Demo member: **Alex Morgan, born 14 March 1990.** The reference is created on the company side, and the call log checks Sidecar's heard reference against it.

---

## Riverside Pharmacy (`app/pharmacy.py`, `app/ivr.py`)

1. Welcome, then a "Say or press N for ..." menu: opening hours, prescription refills, vaccinations, prescription deliveries (decoy). Keys are shuffled per call.
2. The phone system asks for the six-digit prescription number on the keypad and waits up to 90 seconds. Three wrong numbers end the call.
3. Priya, a scripted pharmacist, asks whether the caller wants to collect this afternoon or tomorrow morning, books it, and reads a random reference twice.

Demo prescription number: **482913**.

---

## Text receipt (`app/sms.py`)

After the result, Sidecar texts the caller's number (from the Conversation Relay setup message) with the outcome, reference, and the caller's offer decision or pickup time. Sender: `SMS_FROM`, default alphanumeric `Sidecar`, because the Twilio numbers are voice-only. Alphanumeric senders do not reach US or Canadian numbers, so Sidecar skips `+1` callers and explains why. The receipt fits in one message. Sidecar waits up to 6 seconds for delivery and says the text was sent only once it is delivered; otherwise it says the text is on its way.

---

## Live dashboard (`app/dashboard.py`, `app/dashboard.html`)

A view-only page at `/dashboard`. It polls `/dashboard/state` once a second and draws from the same in-memory call log and `CallHub` session the call uses. Left: caller and Sidecar. Middle: the task, its steps, the open question, the result and reference, and the text receipt. Right: Sidecar and the company, including key presses and safety-check corrections. The last five calls stay available until the server restarts.

---

## Simulator (`app/simulator.py`)

The same menus, Sam, and mock records run as text against `TaskAgent`, with a scripted caller. Scenarios: decline the offer, take the offer, wrong birthday first, details spoken in words, unsure about the offer first. `--noise` adds speech-to-text style errors and splits menus mid-sentence. A run passes only if the gym's own outcome matches the caller's choice and Sidecar's reference equals the one the gym issued.

```bash
python -m app.simulator --runs 200 --noise     # rule-based brain, no API use
python -m app.simulator --runs 5 --llm          # Gemini brain, paced for the free tier
python -m app.simulator --company pharmacy      # only the pharmacy scenarios
```

## Phone-line emulator (`app/line_emulator.py`)

Runs the real server against fake Twilio legs: the caller, the company line, the gym's phone tree, and Sam. Speech is timed and split like real speech-to-text, and every webhook and socket handshake is signed. Each call is checked for the right result and reference, one receipt, correct presses, and no overlapping or lost speech. It never contacts Twilio.

```bash
python -m app.line_emulator --noise --runs 2 --parallel 30
```

---

## Components

| Piece | Role |
|---|---|
| Twilio Sidecar number | Inbound caller; webhook `/twiml` |
| Twilio gym number | Mock company; webhook `/ivr` |
| `/twiml`, `/ws` | Caller Conversation Relay |
| `/twiml/task`, `/ws/task` | Company-line Conversation Relay and `TaskAgent` |
| `/ivr`, `/ivr/node/{node}`, `/ivr/choose/{node}`, `/ivr/queue` | Gym phone tree |
| `/ws/rep` | Sam, the scripted representative |
| Twilio pharmacy number | Mock company; webhook `/pharmacy` |
| `/pharmacy`, `/pharmacy/menu`, `/pharmacy/choose`, `/pharmacy/entry` | Pharmacy phone tree |
| `/ws/pharmacist` | Priya, the scripted pharmacist |
| `CallHub` | Bridge: updates to the caller, answers to the company line |
| `/dashboard`, `/dashboard/state` | Private, view-only live dashboard |
| Call log | Every turn, decision, guardrail change, and the reference check, written on hang-up |
| Fly.io | One always-on 256 MB machine. The three Twilio webhooks point at `sidecar-akode.fly.dev`. Call state and hosted call logs live on that machine |

**Locked:** Python + FastAPI + Gemini free tier + Conversation Relay.

---

## Limits

- 15 Gemini requests per minute per model on the free tier. The brain and the caller use different models.
- Company call: 25 seconds to connect, 300 seconds overall, and a Twilio `time_limit` of 360 seconds. If the call ends before Sidecar joins it, the caller is told at once.
- Reconnect state lives in this one server process. A restart loses live calls.
- Hosted call logs are written on the Fly.io machine and are lost on each deploy. Copy them off before deploying.
- Optional caller limits (`app/limits.py`), on for the hosted server: a timer ends the call with a goodbye, with a Twilio `time_limit` 30 seconds later as a backstop; a cap on calls at once; and a cap on calls in 24 hours counted from Twilio's history.

---

## Non-goals

- Replacing company contact centres (we are not Sierra-for-enterprise).
- Calling live company lines in the judged demo.
- Track 2 character / NPC experience.

---

## Security & secrets

- Secrets only in `.env` (never committed). `keys.txt` and `logs/` are gitignored.
- Webhooks and every Conversation Relay socket require a valid Twilio signature. Health and `/` stay unsigned.
- The outbound call only dials the configured gym or pharmacy number and has a Twilio time limit.
- `/ivr` and `/pharmacy` reject any caller other than Sidecar's number, and reject calls when Sidecar is not calling that company.
- Logs mask caller numbers for text receipts.
- Dashboard data needs a private token sent in a request header. The page inserts call text as plain text and sends a strict content security policy.

---

## Hackathon alignment

| Need | How architecture addresses it |
|---|---|
| Allowed Twilio voice stack | Conversation Relay on the caller line, the company line, and each company's staff member |
| Does real work (Track 1) | Gets through unseen menus, a queue, keypad entry, verification, a retention offer, and a pickup choice, then reports a verified reference |
| Design | Caller stays in a natural conversation and makes every decision by voice |
| Innovation | Live voice questions to the caller while the company call stays open, from any phone |
| Technical depth | Gemini decisions under code guardrails, rule fallback, measured simulator pass rate |
| Demo reliability | Mock company we control; guardrails; fallback brain |
