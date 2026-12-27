"""Deterministic mock gym phone tree for the Sidecar demo."""

from __future__ import annotations

import xml.sax.saxutils as xml_escape

HOLD_SECONDS = 10
CONFIRMATION_PAUSE_SECONDS = 3
CONFIRMATION_SPOKEN = "four eight two one"


def _xml(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<Response>\n{body}\n</Response>\n'


def welcome_twiml(menu_action: str, welcome_url: str) -> str:
    action = xml_escape.escape(menu_action, {'"': "&quot;"})
    home = xml_escape.escape(welcome_url, {'"': "&quot;"})
    return _xml(
        f"""  <Say>Thank you for calling Northline Gym.</Say>
  <Gather input="dtmf" numDigits="1" timeout="12" action="{action}" method="POST">
    <Say>Press 1 for membership. Press 2 for billing.</Say>
  </Gather>
  <Redirect method="POST">{home}</Redirect>"""
    )


def menu_twiml(digits: str, welcome_url: str) -> str:
    choice = (digits or "").strip()
    home = xml_escape.escape(welcome_url)
    if choice == "1":
        return _xml(
            f"""  <Say>Please hold while we cancel the membership.</Say>
  <Pause length="{HOLD_SECONDS}"/>
  <Say>Your membership is cancelled. Your confirmation code is {CONFIRMATION_SPOKEN}. Goodbye.</Say>
  <Pause length="{CONFIRMATION_PAUSE_SECONDS}"/>
  <Hangup/>"""
        )
    if choice == "2":
        return _xml(
            f"""  <Say>Billing is not available in this demo. Returning to the main menu.</Say>
  <Redirect method="POST">{home}</Redirect>"""
        )
    return _xml(f'  <Redirect method="POST">{home}</Redirect>')
