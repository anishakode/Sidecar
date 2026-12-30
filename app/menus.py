"""Read the keypad options a phone menu actually offered."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.numbers import normalize_keys

_KEY = r"(\d|\*|#)"
_LABEL = r"((?:(?!\bpress\b)[^.;:!?])+?)"
_LABEL_THEN_KEY = re.compile(
    r"\b(?:for|to)\s+" + _LABEL + r"\s*,?\s*(?:please\s+)?press\s+(?:the\s+)?" + _KEY,
    re.I,
)
_KEY_THEN_LABEL = re.compile(
    r"\bpress\s+(?:the\s+)?" + _KEY + r"(?:\s+key)?\s*,?\s+(?:for|to)\s+" + _LABEL + r"(?=[.,;:!?]|\s+press\b|$)",
    re.I,
)
_SAY_OR_PRESS = re.compile(
    r"\bsay\s+((?:(?!\b(?:press|say)\b)[^.;:!?])+?)\s*,?\s+or\s+press\s+(?:the\s+)?" + _KEY,
    re.I,
)
_SAY_OR_PRESS_FOR = re.compile(
    r"\bsay\s+or\s+press\s+(?:the\s+)?" + _KEY + r"\s*,?\s+(?:for|to)\s+" + _LABEL + r"(?=[.,;:!?]|\s+(?:say|press)\b|$)",
    re.I,
)
_PRESS_ONLY = re.compile(r"\bpress\s+(?:the\s+)?" + _KEY, re.I)


@dataclass(frozen=True)
class MenuChoice:
    key: str
    label: str


def _clean_label(label: str) -> str:
    value = re.sub(r"\s+", " ", label).strip(" ,")
    # "recorded for training for billing, press 1" with the full stop lost: the option starts at the last "for".
    value = re.split(r"\bfor\s+", value, flags=re.I)[-1]
    value = re.sub(r"^(?:and|or)\s+", "", value, flags=re.I)
    return value.strip(" ,")


def _labelled(text: str, pattern: re.Pattern[str], key_group: int, label_group: int) -> list[tuple[int, MenuChoice]]:
    found: list[tuple[int, MenuChoice]] = []
    taken: set[str] = set()
    for match in pattern.finditer(text):
        key = match.group(key_group)
        label = _clean_label(match.group(label_group))
        if key in taken or not label:
            continue
        taken.add(key)
        found.append((match.start(), MenuChoice(key=key, label=label)))
    return found


def parse_menu(text: str) -> list[MenuChoice]:
    """Every 'for X press N' or 'press N for X' option, in the order spoken.

    Speech-to-text often drops the full stop between options, so "for billing, press 1
    to cancel a booking, press 2" can be read either way. The style that labels more keys
    wins; a tie keeps both, with 'press N for X' first.
    """
    normalized = normalize_keys(text)
    key_first = _labelled(normalized, _KEY_THEN_LABEL, 1, 2)
    label_first = _labelled(normalized, _LABEL_THEN_KEY, 2, 1)
    spoken = _labelled(normalized, _SAY_OR_PRESS, 2, 1) or _labelled(normalized, _SAY_OR_PRESS_FOR, 1, 2)
    if spoken and len(spoken) >= max(len(key_first), len(label_first)):
        styles = [spoken]
    elif len(label_first) > len(key_first):
        styles = [label_first]
    elif len(key_first) > len(label_first):
        styles = [key_first]
    else:
        styles = [key_first, label_first]
    found: list[tuple[int, MenuChoice]] = []
    taken: set[str] = set()
    for style in styles:
        for start, choice in style:
            if choice.key not in taken:
                taken.add(choice.key)
                found.append((start, choice))
    for match in _PRESS_ONLY.finditer(normalized):
        key = match.group(1)
        if key not in taken:
            taken.add(key)
            found.append((match.start(), MenuChoice(key=key, label="")))
    found.sort(key=lambda item: item[0])
    return [choice for _start, choice in found]


def offered_keys(text: str) -> set[str]:
    return {choice.key for choice in parse_menu(text)}


def label_for(text: str, key: str) -> str:
    for choice in parse_menu(text):
        if choice.key == key and choice.label:
            return choice.label
    return ""


def normalize_key_press(raw: str) -> str:
    """Accept '3', 'three', 'star', or '#' and return one keypad symbol, or ''."""
    value = normalize_keys(str(raw or "")).strip()
    keys = re.findall(r"\d|\*|#", value)
    return keys[0] if len(keys) == 1 else ""
