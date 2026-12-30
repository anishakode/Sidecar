"""Turn spoken numbers, dates, and reference codes into plain digits."""

from __future__ import annotations

import re
from datetime import date

_UNITS = {
    "zero": 0,
    "oh": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
_TEENS = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_ORDINALS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "thirtieth": 30,
}
MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sept": 9,
    "sep": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}
_MONTH_NAMES = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)

_CHUNK = re.compile(r"[A-Za-z]+|[^A-Za-z]+")
_SPOKEN_KEYS = (
    (re.compile(r"\b(?:the\s+)?(?:star|asterisk)(?:\s+key)?\b", re.I), "*"),
    (re.compile(r"\b(?:the\s+)?(?:hash|pound)(?:\s+key|\s+sign)?\b", re.I), "#"),
)


def _two_digit(words: list[str], i: int) -> tuple[int, int, bool] | None:
    """Parse 0-99 starting at words[i]. Returns value, words used, is_ordinal."""
    if i >= len(words):
        return None
    word = words[i]
    if word in _TENS:
        value = _TENS[word]
        if i + 1 < len(words):
            nxt = words[i + 1]
            if nxt in _UNITS and _UNITS[nxt] > 0 and nxt != "oh":
                return value + _UNITS[nxt], 2, False
            if nxt in _ORDINALS and _ORDINALS[nxt] < 10:
                return value + _ORDINALS[nxt], 2, True
        return value, 1, False
    if word in _TEENS:
        return _TEENS[word], 1, False
    if word in _ORDINALS:
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if word in {"first", "second"} and nxt != "of" and nxt not in MONTHS:
            return None
        return _ORDINALS[word], 1, True
    if word in _UNITS and word != "oh":
        return _UNITS[word], 1, False
    return None


def _parse_number(words: list[str], i: int) -> tuple[str, int] | None:
    """Parse one spoken number at words[i]. Returns numeral text and words used."""
    word = words[i]
    if word in _UNITS and i + 1 < len(words) and words[i + 1] == "thousand":
        value = _UNITS[word] * 1000
        used = 2
        j = i + 2
        if j < len(words) and words[j] == "and":
            j += 1
        rest = _two_digit(words, j)
        if rest is not None and not rest[2]:
            value += rest[0]
            used = j - i + rest[1]
        return str(value), used

    first = _two_digit(words, i)
    if first is None:
        return None
    value, used, ordinal = first
    if ordinal:
        return _ordinal(value), used

    if 10 <= value <= 99 and i + used < len(words):
        j = i + used
        if words[j] == "oh" and j + 1 < len(words) and words[j + 1] in _UNITS:
            return str(value * 100 + _UNITS[words[j + 1]]), used + 2
        if words[j] == "hundred":
            return str(value * 100), used + 1
        second = _two_digit(words, j)
        if second is not None and second[0] >= 10 and not second[2]:
            return str(value * 100 + second[0]), used + second[1]
    return str(value), used


def _ordinal(value: int) -> str:
    if 10 <= value % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def normalize_numbers(text: str) -> str:
    """Rewrite spoken number words as numerals, keeping everything else."""
    source = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", text or "")
    tokens = _CHUNK.findall(source)
    out: list[str] = []
    t = 0
    while t < len(tokens):
        token = tokens[t]
        if not token[0].isalpha():
            out.append(token)
            t += 1
            continue
        group = [token.lower()]
        k = t + 2
        while k < len(tokens) and tokens[k - 1].isspace() and tokens[k][0].isalpha():
            group.append(tokens[k].lower())
            k += 2
        parsed = _parse_number(group, 0)
        if parsed is None:
            out.append(token)
            t += 1
            continue
        numeral, used = parsed
        out.append(numeral)
        t += 2 * used - 1
    return "".join(out)


def normalize_keys(text: str) -> str:
    """Rewrite spoken numbers and the star or hash key as keypad symbols."""
    value = normalize_numbers(text)
    for pattern, symbol in _SPOKEN_KEYS:
        value = pattern.sub(symbol, value)
    return value


def number_tokens(text: str) -> set[str]:
    """Every number mentioned, as plain integers, plus joined single-digit runs."""
    normalized = normalize_numbers(text)
    found = {str(int(match)) for match in re.findall(r"\d+", normalized)}
    found.update(digit_runs(normalized))
    parsed = parse_date(normalized)
    if parsed is not None:
        found.update({str(parsed.day), str(parsed.month), str(parsed.year)})
    return found


def digit_runs(text: str) -> list[str]:
    """Digits spoken one after another, joined, such as '4, 8, 2, 1' to '4821'."""
    normalized = normalize_numbers(text)
    runs = re.findall(r"\d+(?:[\s,.\-]+\d+)*", normalized)
    return [re.sub(r"\D", "", run) for run in runs]


_REFERENCE_ANCHOR = re.compile(r"\b(?:reference|confirmation|code)\b", re.I)


def reference_codes(text: str, *, min_len: int = 4, max_len: int = 8) -> list[str]:
    """Codes spoken after 'reference', 'confirmation', or 'code', in order."""
    normalized = normalize_numbers(text)
    anchor = _REFERENCE_ANCHOR.search(normalized)
    if anchor is None:
        return []
    codes: list[str] = []
    for run in digit_runs(normalized[anchor.end() :]):
        if len(run) == 2 * min_len and run[:min_len] == run[min_len:]:
            run = run[:min_len]
        if min_len <= len(run) <= max_len and run not in codes:
            codes.append(run)
    return codes


_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_MONTH = r"(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
_YEAR = r"(?:(?:in|of|year|the year)\s+)?(\d{4}|(?:19|20)[\s.\-]\d{2}(?!\d))"
_DATE_PATTERNS = (
    ("dmy", re.compile(_DAY + r"\s*,?\s*(?:of\s+)?" + _MONTH + r"\s*,?\s*" + _YEAR, re.I)),
    ("mdy", re.compile(_MONTH + r"\s+(?:the\s+)?" + _DAY + r"\s*,?\s*" + _YEAR, re.I)),
    ("numeric", re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b")),
)


def parse_date(text: str) -> date | None:
    """Read a spoken or written date of birth.

    Numeric dates are month first unless the first number cannot be a month,
    because Conversation Relay's default en-US speech-to-text writes 03/14/1990.
    """
    normalized = normalize_numbers(text)
    for kind, pattern in _DATE_PATTERNS:
        match = pattern.search(normalized)
        if not match:
            continue
        try:
            year = int(re.sub(r"\D", "", match.group(3)))
            if kind == "dmy":
                return date(year, MONTHS[match.group(2).lower()], int(match.group(1)))
            if kind == "mdy":
                return date(year, MONTHS[match.group(1).lower()], int(match.group(2)))
            return _numeric_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except (ValueError, KeyError):
            continue
    return None


def _numeric_date(first: int, second: int, year: int) -> date:
    if first > 12:
        return date(year, second, first)
    try:
        return date(year, first, second)
    except ValueError:
        return date(year, second, first)


def speakable_dates(text: str) -> str:
    """Rewrite numeric dates such as 03/14/1990 as 14 March 1990 for text-to-speech."""

    def replace(match: re.Match[str]) -> str:
        try:
            return spoken_date(_numeric_date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
        except ValueError:
            return match.group(0)

    def join_year(match: re.Match[str]) -> str:
        year = match.group(3)
        if year.isdigit():
            return match.group(0)
        return match.group(0)[: -len(year)] + re.sub(r"\D", "", year)

    value = _DATE_PATTERNS[2][1].sub(replace, text or "")
    for _kind, pattern in _DATE_PATTERNS[:2]:
        value = pattern.sub(join_year, value)
    return value


def spoken_date(value: date) -> str:
    return f"{value.day} {_MONTH_NAMES[value.month - 1].title()} {value.year}"


def spoken_digits(code: str) -> str:
    """Write a code so TTS reads it one digit at a time."""
    return ", ".join(ch for ch in code if ch.isdigit())
