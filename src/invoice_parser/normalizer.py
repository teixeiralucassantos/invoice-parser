"""Cleanup of raw OCR text before field extraction.

OCR engines routinely confuse visually similar glyphs and scatter stray
whitespace. Normalising first means the extraction patterns stay simple.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from .patterns import CURRENCY_SYMBOLS, NOISE_LINES

# Digit-context confusions. Applied only inside numeric runs so that words are
# never damaged: "Oil" must not become "0il".
_DIGIT_CONFUSIONS = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8"})

_NUMERIC_RUN = re.compile(r"(?<![A-Za-z])[0-9OolISB]{2,}(?:[.,][0-9OolISB]+)*(?![A-Za-z])")
_MULTISPACE = re.compile(r"[ \t ]{2,}")
_REPEATED_PUNCT = re.compile(r"([.,;:])\1+")


def repair_digits(text: str) -> str:
    """Fix letter-for-digit OCR errors inside runs that are mostly numeric."""

    def fix(match: re.Match[str]) -> str:
        run = match.group(0)
        # The pattern already refuses runs glued to other letters, so a run that
        # contains a real digit is a number with OCR damage rather than a word.
        if any(ch.isdigit() for ch in run):
            return run.translate(_DIGIT_CONFUSIONS)
        return run

    return _NUMERIC_RUN.sub(fix, text)


def normalize_text(text: str, *, fix_digits: bool = True) -> str:
    """Return ``text`` with unicode, whitespace and punctuation normalised."""
    text = text.lstrip("﻿")  # byte-order mark from Windows-written files
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _REPEATED_PUNCT.sub(r"\1", text)
    if fix_digits:
        text = repair_digits(text)
    return text


def useful_lines(text: str) -> list[str]:
    """Split into lines, dropping rulers, page markers and blank rows."""
    lines: list[str] = []
    for raw in normalize_text(text).split("\n"):
        line = raw.rstrip()
        if not line.strip() or NOISE_LINES.match(line.strip()):
            continue
        lines.append(line)
    return lines


def detect_currency(text: str) -> str | None:
    """Best-effort ISO currency code for the document.

    Symbols are checked longest-first so that ``R$`` wins over ``$``.
    """
    from .patterns import CURRENCY_CODES

    code = CURRENCY_CODES.search(text)
    if code:
        return code.group(1)
    for symbol in sorted(CURRENCY_SYMBOLS, key=len, reverse=True):
        if symbol in text:
            return CURRENCY_SYMBOLS[symbol]
    return None


def parse_amount(raw: str) -> Decimal | None:
    """Convert a printed monetary string to :class:`~decimal.Decimal`.

    Handles both ``1.234,56`` (comma decimal) and ``1,234.56`` (dot decimal) by
    looking at which separator appears last.
    """
    cleaned = re.sub(r"[^\d.,\-]", "", raw).strip()
    if not cleaned or cleaned in {"-", ".", ","}:
        return None

    last_dot = cleaned.rfind(".")
    last_comma = cleaned.rfind(",")

    if last_comma > last_dot:
        # Comma is the decimal separator.
        cleaned = cleaned.replace(".", "").replace(" ", "").replace(",", ".")
    elif last_dot > last_comma:
        cleaned = cleaned.replace(",", "")
    else:
        cleaned = cleaned.replace(",", "").replace(".", "")

    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def collapse_spaces(line: str) -> str:
    """Collapse runs of whitespace to a single space."""
    return _MULTISPACE.sub(" ", line).strip()


def split_columns(line: str, *, min_gap: int = 2) -> list[str]:
    """Split a text-table row on runs of >= ``min_gap`` spaces (or a tab)."""
    parts = re.split(rf"\t|[  ]{{{min_gap},}}", line.strip())
    return [p.strip() for p in parts if p.strip()]
