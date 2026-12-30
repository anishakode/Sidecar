"""Text-message receipt after a finished company call."""

from __future__ import annotations

import logging
import re
import time

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.config import Settings
from app.goals import goal_for_outcome

logger = logging.getLogger("sidecar.sms")

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


SMS_LIMIT = 160
DELIVERY_WAIT_SECONDS = 6.0
_GSM = re.compile(r"[^A-Za-z0-9 \n.,:;!?'\"()£$%&+\-/]")


def receipt_text(*, company: str, outcome: str, reference: str, decisions: list[str], detail: str = "") -> str:
    """A receipt that fits in one text message."""
    goal = goal_for_outcome(outcome)
    what = goal.receipt_for(outcome, detail).replace(goal.company, company, 1)
    what = _GSM.sub("", what)
    head = f"Sidecar receipt: {what}\n" + (f"Reference: {reference}" if reference else "Reference: not heard clearly")
    tail = "\nNo replies to this sender."
    choice = ""
    if decisions:
        room = SMS_LIMIT - len(head) - len(tail) - 1
        choice = _GSM.sub("", decisions[0].replace("’", "'")).strip()
        if len(choice) > room:
            choice = choice[: max(0, room - 3)].rstrip() + "..."
        choice = f"\n{choice}" if room > 12 and choice else ""
    return f"{head}{choice}{tail}"[:SMS_LIMIT]


def receipt_unreachable(settings: Settings, to: str) -> bool:
    """True when the sender name cannot reach this caller, as with US and Canadian numbers."""
    named_sender = not _E164.match(settings.sms_from or "")
    return bool(settings.sms_receipts and named_sender and _E164.match(to or "") and to.startswith("+1"))


def masked(number: str) -> str:
    return f"{number[:4]}...{number[-3:]}" if len(number) > 7 else "unknown"


def send_receipt(settings: Settings, to: str, body: str) -> tuple[bool, str]:
    """Send one receipt. Returns whether Twilio accepted it, and a short reason."""
    if not settings.sms_receipts:
        return False, "text receipts are turned off"
    if not _E164.match(to or ""):
        return False, "no caller number to text"
    if receipt_unreachable(settings, to):
        return False, "text receipts are not available for this number"
    if not (settings.twilio_account_sid and settings.twilio_auth_token):
        return False, "Twilio is not configured"
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    try:
        message = client.messages.create(to=to, from_=settings.sms_from, body=body)
    except TwilioRestException as exc:
        logger.warning("receipt text refused to=%s code=%s msg=%s", masked(to), exc.code, exc.msg)
        return False, f"Twilio refused the text (error {exc.code})"
    except Exception:
        logger.exception("receipt text failed to=%s", masked(to))
        return False, "the text could not be sent"
    status = str(getattr(message, "status", "") or "")
    logger.info("receipt text accepted to=%s status=%s", masked(to), status)
    give_up = time.monotonic() + DELIVERY_WAIT_SECONDS
    while status not in {"delivered", "failed", "undelivered"} and time.monotonic() < give_up:
        time.sleep(1.0)
        try:
            status = str(client.messages(message.sid).fetch().status or status)
        except Exception:
            logger.warning("could not check receipt delivery to=%s", masked(to))
            break
    logger.info("receipt text status to=%s status=%s", masked(to), status)
    if status in {"failed", "undelivered"}:
        return False, f"Twilio marked the text {status}"
    return True, status or "accepted"
