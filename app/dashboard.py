"""View-only live dashboard of the caller's call and the company call."""

from __future__ import annotations

import hmac
import logging
import re
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi.responses import HTMLResponse, JSONResponse, Response

from app.call_log import ROOT, CallLog, CallLogBook
from app.calls import CallHub, TaskSession
from app.prompts import for_company

PAGE = Path(__file__).with_name("dashboard.html")
LINK_FILE = ROOT / "logs" / "dashboard-link.txt"
MIN_TOKEN_LENGTH = 16
MAX_TURNS = 400

_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
}
_CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"

_SIDES = {
    "caller": "caller",
    "sidecar": "caller",
    "event": "caller",
    "company": "company",
    "to_company": "company",
    "press": "company",
    "guard": "company",
}


class QuietPolling(logging.Filter):
    """Keep the once-a-second dashboard refresh out of the server's access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args if isinstance(record.args, tuple) else ()
        return not (len(args) >= 5 and args[2] == "/dashboard/state" and args[4] == 200)


def _result_text(agent: Any) -> str:
    text = agent.result_line().removeprefix("Done.").strip()
    if agent.result_reference:
        text = text.rpartition(" The reference is ")[0] or text
    return text


def task_snapshot(session: TaskSession) -> dict[str, Any]:
    agent = session.agent
    goal = agent.goal
    done = session.stage == "done"
    stage = session.stage
    if stage == "talking" and not agent.person_seen:
        stage = "holding" if agent.held else "menu"
    return {
        "company": goal.company,
        "goal": goal.caller_phrase,
        "stage": stage,
        "status": for_company(session.spoken, goal.company, goal.short),
        "question": session.pending_question,
        "person": agent.rep_name if agent.person_seen else "",
        "person_seen": agent.person_seen,
        "held": agent.held,
        "attempt": session.attempt,
        "result": _result_text(agent) if done else "",
        "reference": agent.result_reference if done else "",
    }


def call_view(log: CallLog, hub: CallHub) -> dict[str, Any]:
    session = hub.get(log.call_sid) if log.ended_at is None else None
    task = task_snapshot(session) if session is not None else log.task
    person = task.get("person", "")
    named = re.compile(rf"\b{re.escape(person)}\b", re.IGNORECASE) if person else None
    talking = False
    turns = []
    for turn in log.turns[-MAX_TURNS:]:
        side = _SIDES.get(turn.kind)
        if side is None:
            continue
        text = turn.text
        who = turn.speaker
        if turn.kind == "guard":
            text = text.rpartition("Guardrail: ")[2] or text
        elif turn.kind == "event" and text.startswith("Called the "):
            talking = False
        elif turn.kind == "company" and named is not None and who.lower() in task["company"].lower():
            talking = talking or bool(named.search(text))
            if talking:
                who = person
        turns.append(
            {
                "at": turn.when.strftime("%H:%M:%S"),
                "side": side,
                "kind": turn.kind,
                "who": who,
                "text": text,
                "note": turn.note,
            }
        )
    end = log.ended_at or datetime.now()
    return {
        "id": log.call_sid[-6:],
        "live": log.ended_at is None,
        "started": log.started_at.strftime("%H:%M"),
        "seconds": int((end - log.started_at).total_seconds()),
        "task": task,
        "receipt": log.receipt,
        "asked": log.asked,
        "gemini": log.gemini_decisions,
        "guards": log.guard_fixes,
        "turns": turns,
    }


class Dashboard:
    def __init__(self, token: str = "") -> None:
        self.token = token if len(token) >= MIN_TOKEN_LENGTH else secrets.token_urlsafe(24)

    def allowed(self, authorization: str) -> bool:
        scheme, _, given = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not given:
            return False
        return hmac.compare_digest(given.strip().encode(), self.token.encode())

    def page(self) -> Response:
        return HTMLResponse(PAGE.read_text(encoding="utf-8"), headers={**_HEADERS, "Content-Security-Policy": _CSP})

    def state(self, authorization: str, logs: CallLogBook, hub: CallHub) -> Response:
        if not self.allowed(authorization):
            return JSONResponse({"error": "private link required"}, status_code=401, headers=_HEADERS)
        ordered = sorted(logs.recent(), key=lambda log: log.ended_at or datetime.max, reverse=True)
        return JSONResponse({"calls": [call_view(log, hub) for log in ordered]}, headers=_HEADERS)

    def save_link(self, port: int, public_host: str = "", path: Path = LINK_FILE) -> Path:
        """Keep the private link out of the logs by writing it to an ignored file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"http://localhost:{port}/dashboard#{self.token}"]
        if public_host:
            lines.append(f"https://{public_host}/dashboard#{self.token}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
