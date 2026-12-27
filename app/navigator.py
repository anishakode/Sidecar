"""Constrained listener for the mock gym phone tree."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PRESS_ONE = re.compile(
    r"press\s*(?:1|one)|for membership",
    re.IGNORECASE,
)
_MENU_COMPLETE = re.compile(
    r"press\s*(?:2|two)|billing",
    re.IGNORECASE,
)
_HOLD = re.compile(r"\bhold\b", re.IGNORECASE)
_SUCCESS = re.compile(
    r"cancel+ed|confirmation code|four eight two one|four eight two",
    re.IGNORECASE,
)


@dataclass
class NavAction:
    digits: str | None = None
    spoken_to_user: str | None = None
    done: bool = False
    stage: str | None = None
    wait_for_menu: bool = False


class GymNavigator:
    """Listen to gym prompts and decide the next demo action."""

    def __init__(self) -> None:
        self.pressed = False
        self.on_hold = False
        self.done = False
        self.heard_confirmation_code = False
        self.heard_menu = ""
        self.waiting_for_menu = False

    def on_prompt(self, text: str) -> NavAction:
        heard = (text or "").strip()
        if not heard or self.done:
            return NavAction()

        if _SUCCESS.search(heard):
            self.done = True
            self.waiting_for_menu = False
            self.heard_confirmation_code = bool(
                re.search(r"confirmation code|four eight two one|four eight two", heard, re.I)
            )
            return NavAction(done=True, stage="done")

        if _HOLD.search(heard) and not self.on_hold:
            self.on_hold = True
            self.waiting_for_menu = False
            return NavAction(stage="holding", spoken_to_user="hold")

        if self.on_hold:
            return NavAction()

        if _PRESS_ONE.search(heard) or _MENU_COMPLETE.search(heard) or self.waiting_for_menu:
            self.heard_menu = f"{self.heard_menu} {heard}".strip()
            if _PRESS_ONE.search(self.heard_menu) and _MENU_COMPLETE.search(self.heard_menu):
                return self.press_menu_now()
            if _PRESS_ONE.search(self.heard_menu) and not self.pressed:
                self.waiting_for_menu = True
                return NavAction(stage="menu", wait_for_menu=True)

        return NavAction()

    def press_menu_now(self) -> NavAction:
        """Press 1 after the full menu, or after the short wait for a missing fragment."""
        if self.pressed or self.on_hold or self.done:
            return NavAction()
        if not _PRESS_ONE.search(self.heard_menu):
            return NavAction()
        first_press = not self.pressed
        self.pressed = True
        self.waiting_for_menu = False
        return NavAction(
            digits="1",
            stage="menu",
            spoken_to_user="menu" if first_press else None,
        )
