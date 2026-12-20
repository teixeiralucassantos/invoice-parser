"""Date recognition for invoice text.

Day/month order is genuinely ambiguous in ``03/04/2024``. Rather than guessing
silently, the caller picks a ``day_first`` policy and impossible readings are
resolved automatically (``25/12`` can only be day-first).
"""

from __future__ import annotations

from datetime import date

from .patterns import DATE_PATTERNS, MONTH_NAMES, TEXTUAL_DATE


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _resolve_ambiguous(a: int, b: int, year: int, day_first: bool) -> date | None:
    """Resolve ``a/b/year`` where a and b may be day and month in either order."""
    if a > 12 and b <= 12:          # a cannot be a month
        return _safe_date(year, b, a)
    if b > 12 and a <= 12:          # b cannot be a month
        return _safe_date(year, a, b)
    if day_first:
        return _safe_date(year, b, a)
    return _safe_date(year, a, b)


def parse_date(text: str, *, day_first: bool = True) -> date | None:
    """Extract the first date found in ``text``, or ``None``."""
    match = TEXTUAL_DATE.search(text)
    if match:
        day, month_word, year = match.groups()
        key = month_word.lower().strip(".")
        month = MONTH_NAMES.get(key) or MONTH_NAMES.get(key[:3])
        if month:
            parsed = _safe_date(int(year), month, int(day))
            if parsed:
                return parsed

    for pattern, kind in DATE_PATTERNS:
        found = pattern.search(text)
        if not found:
            continue
        first, second, third = (int(g) for g in found.groups())

        if kind == "ymd":
            parsed = _safe_date(first, second, third)
        elif kind == "dmy":
            parsed = _safe_date(third, second, first)
        elif kind == "dmy_short":
            century = 2000 if third < 70 else 1900
            parsed = _resolve_ambiguous(first, second, century + third, day_first)
        else:
            parsed = _resolve_ambiguous(first, second, third, day_first)

        if parsed:
            return parsed
    return None


def find_all_dates(text: str, *, day_first: bool = True) -> list[date]:
    """Every distinct date in ``text``, in order of appearance."""
    found: list[date] = []
    for line in text.split("\n"):
        parsed = parse_date(line, day_first=day_first)
        if parsed and parsed not in found:
            found.append(parsed)
    return found
