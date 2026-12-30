"""TwiML for the Northline Gym phone tree: menus, hold, queue key, then Sam."""

from __future__ import annotations

import xml.sax.saxutils as xml_escape

from app import pharmacy
from app.company import (
    HOLD_INTRO,
    HOLD_SECONDS,
    INFO,
    INVALID_LINE,
    NO_INPUT_LINE,
    QUEUE_SECONDS,
    QUEUE_THANKS,
    QUEUE_TIMEOUT,
    QUEUE_WRONG,
    RETURN_LINE,
    WELCOME,
    GymLayout,
)

GATHER_TIMEOUT_SECONDS = 10
QUEUE_GATHER_SECONDS = 8


def _xml(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<Response>\n{body}\n</Response>\n'


def _text(value: str) -> str:
    return xml_escape.escape(value)


def _attr(value: str) -> str:
    return xml_escape.escape(value, {'"': "&quot;", "'": "&apos;"})


def _menu_gather(layout: GymLayout, node: str, base: str, lead: str = "") -> str:
    spoken = f"{lead} {layout.menu_line(node)}".strip()
    action = _attr(f"{base}/ivr/choose/{node}")
    again = _attr(f"{base}/ivr/node/{node}?again=1")
    return (
        f'  <Gather input="dtmf" numDigits="1" timeout="{GATHER_TIMEOUT_SECONDS}" action="{action}" method="POST">\n'
        f"    <Say>{_text(spoken)}</Say>\n"
        f"  </Gather>\n"
        f'  <Redirect method="POST">{again}</Redirect>'
    )


def welcome_twiml(layout: GymLayout, base: str) -> str:
    return _xml(f"  <Say>{_text(WELCOME)}</Say>\n" + _menu_gather(layout, "main", base))


def node_twiml(layout: GymLayout, node: str, base: str, *, again: bool = False) -> str:
    lead = NO_INPUT_LINE if again else ""
    return _xml(_menu_gather(layout, node, base, lead))


def choose_twiml(layout: GymLayout, node: str, digits: str, base: str) -> str:
    target = layout.resolve(node, digits)
    if target is None:
        return _xml(_menu_gather(layout, node, base, INVALID_LINE))
    if target.startswith("node:"):
        return _xml(_menu_gather(layout, target.split(":", 1)[1], base))
    if target.startswith("info:"):
        info = INFO[target.split(":", 1)[1]]
        return _xml(_menu_gather(layout, node, base, f"{info} {RETURN_LINE}"))
    return hold_twiml(layout, base)


def hold_twiml(layout: GymLayout, base: str) -> str:
    return _xml(
        f"  <Say>{_text(HOLD_INTRO)}</Say>\n"
        f'  <Pause length="{HOLD_SECONDS}"/>\n'
        + _queue_gather(layout, base)
    )


def _queue_gather(layout: GymLayout, base: str, lead: str = "") -> str:
    spoken = f"{lead} {layout.queue_line()}".strip()
    action = _attr(f"{base}/ivr/queue")
    return (
        f'  <Gather input="dtmf" numDigits="1" timeout="{QUEUE_GATHER_SECONDS}" action="{action}" method="POST">\n'
        f"    <Say>{_text(spoken)}</Say>\n"
        f"  </Gather>\n"
        f"  <Say>{_text(QUEUE_TIMEOUT)}</Say>\n"
        f"  <Hangup/>"
    )


def queue_twiml(
    layout: GymLayout,
    digits: str,
    base: str,
    *,
    rep_relay: str,
) -> str:
    if (digits or "").strip()[:1] != layout.queue_key:
        return _xml(_queue_gather(layout, base, QUEUE_WRONG))
    return _xml(
        f"  <Say>{_text(QUEUE_THANKS)}</Say>\n"
        f'  <Pause length="{QUEUE_SECONDS}"/>\n'
        f"{rep_relay}\n"
        f"  <Hangup/>"
    )


# ---------------------------------------------------------------- Riverside Pharmacy


def _pharmacy_menu(layout: pharmacy.PharmacyLayout, base: str, lead: str = "") -> str:
    spoken = f"{lead} {layout.menu_line()}".strip()
    action = _attr(f"{base}/pharmacy/choose")
    again = _attr(f"{base}/pharmacy/menu")
    return (
        f'  <Gather input="dtmf" numDigits="1" timeout="{pharmacy.MENU_TIMEOUT_SECONDS}" action="{action}" method="POST">\n'
        f"    <Say>{_text(spoken)}</Say>\n"
        f"  </Gather>\n"
        f'  <Redirect method="POST">{again}</Redirect>'
    )


def _pharmacy_entry(base: str, lead: str = "") -> str:
    spoken = f"{lead} {pharmacy.ENTRY_LINE}".strip()
    action = _attr(f"{base}/pharmacy/entry")
    return (
        f'  <Gather input="dtmf" numDigits="{pharmacy.RX_DIGITS}" finishOnKey="#" timeout="{pharmacy.ENTRY_TIMEOUT_SECONDS}" action="{action}" method="POST">\n'
        f"    <Say>{_text(spoken)}</Say>\n"
        f"  </Gather>\n"
        f"  <Say>{_text(pharmacy.ENTRY_TIMEOUT)}</Say>\n"
        f"  <Hangup/>"
    )


def pharmacy_welcome_twiml(layout: pharmacy.PharmacyLayout, base: str, *, again: bool = False) -> str:
    if again:
        return _xml(_pharmacy_menu(layout, base, pharmacy.NO_INPUT_LINE))
    return _xml(f"  <Say>{_text(pharmacy.WELCOME)}</Say>\n" + _pharmacy_menu(layout, base))


def pharmacy_choose_twiml(layout: pharmacy.PharmacyLayout, digits: str, base: str) -> str:
    target = layout.resolve(digits)
    if target is None:
        return _xml(_pharmacy_menu(layout, base, pharmacy.INVALID_LINE))
    if target.startswith("info:"):
        info = pharmacy.INFO[target.split(":", 1)[1]]
        return _xml(_pharmacy_menu(layout, base, f"{info} {pharmacy.RETURN_LINE}"))
    return _xml(_pharmacy_entry(base))


def pharmacy_entry_twiml(digits: str, base: str, *, rep_relay: str, misses: int = 0) -> str:
    if (digits or "").strip().rstrip("#") != pharmacy.DEMO_RX:
        if misses >= 3:
            return _xml(f"  <Say>{_text(pharmacy.ENTRY_WRONG + ' Goodbye.')}</Say>\n  <Hangup/>")
        return _xml(_pharmacy_entry(base, pharmacy.ENTRY_WRONG))
    return _xml(
        f"  <Say>{_text(pharmacy.ENTRY_OK)}</Say>\n"
        f'  <Pause length="{pharmacy.HOLD_SECONDS}"/>\n'
        f"{rep_relay}\n"
        f"  <Hangup/>"
    )
