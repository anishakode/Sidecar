"""Constrained listener for the mock gym phone tree."""

from __future__ import annotations

import re
from dataclasses import dataclass

_MENU = re.compile(
    r"press\s*(?:1|one)|for membership|membership",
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


class GymNavigator:
    """Listen to gym prompts and decide the next demo action."""

    def __init__(self) -> None:
        self.pressed = False
        self.on_hold = False
        self.done = False
        self.heard_confirmation_code = False

    def on_prompt(self, text: str) -> NavAction:
        heard = (text or "").strip()
        if not heard or self.done:
            return NavAction()

        if _SUCCESS.search(heard):
            self.done = True
            self.heard_confirmation_code = bool(
                re.search(r"confirmation code|four eight two one|four eight two", heard, re.I)
            )
            return NavAction(done=True, stage="done")

        if _HOLD.search(heard) and not self.on_hold:
            self.on_hold = True
            return NavAction(stage="holding", spoken_to_user="hold")

        if _MENU.search(heard) and not self.on_hold:
            first_press = not self.pressed
            self.pressed = True
            return NavAction(
                digits="1",
                stage="menu",
                spoken_to_user="menu" if first_press else None,
            )

        return NavAction()
