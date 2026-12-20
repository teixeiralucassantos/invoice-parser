"""Field extraction: turns normalised invoice text into an :class:`Invoice`."""

from __future__ import annotations

import logging
import re
from decimal import Decimal

from .dates import parse_date
from .models import Field, Invoice, LineItem
from .normalizer import (
    collapse_spaces,
    detect_currency,
    normalize_text,
    parse_amount,
    split_columns,
    useful_lines,
)
from .patterns import AMOUNT, EMAIL, LABELS, QUANTITY_HINT, TAX_ID

logger = logging.getLogger(__name__)

# Confidence awarded by how the value was located.
_CONF_LABEL_SAME_LINE = 0.95
_CONF_LABEL_NEXT_LINE = 0.75
_CONF_INFERRED = 0.45

_TABLE_HEADER = re.compile(
    r"\b(description|descricao|descrição|item|produto|servico|serviço)\b"
    r".*\b(amount|total|valor|price|preco|preço)\b",
    re.IGNORECASE,
)

_TABLE_END = re.compile(
    r"^\s*(subtotal|sub total|total|valor total|tax|imposto|icms|notes?|observa)",
    re.IGNORECASE,
)

# Noise that may legitimately sit next to a monetary value on a totals row:
# a parenthetical rate, a percentage, a currency symbol or an ISO code.
_PARENTHETICAL = re.compile(r"\([^)]*\)")
_PERCENTAGE = re.compile(r"\d+(?:[.,]\d+)?\s*%")
_CURRENCY_TOKEN = re.compile(
    r"R\$|US\$|[$€£¥]|\b(BRL|USD|EUR|GBP|JPY|CAD|AUD|CHF|ARS|MXN)\b"
)
_WORD = re.compile(r"[A-Za-zÀ-ÿ]{2,}")


def _is_totals_row(remainder: str) -> bool:
    """True when what follows a money label is only a value, not prose.

    Guards against item descriptions that happen to start with a totals word,
    such as a "Shipping handling" row inside the line-item table.
    """
    stripped = _PARENTHETICAL.sub(" ", remainder)
    stripped = _PERCENTAGE.sub(" ", stripped)
    stripped = _CURRENCY_TOKEN.sub(" ", stripped)
    return not _WORD.search(stripped)


def _label_positions(line: str, labels: tuple[str, ...]) -> int | None:
    """Index just past the longest matching label in ``line``, else ``None``.

    Longest-first matching stops ``total`` from shadowing ``total due``.
    """
    lowered = line.lower()
    best: int | None = None
    for label in sorted(labels, key=len, reverse=True):
        idx = lowered.find(label)
        if idx == -1:
            continue
        # Require a word boundary before the label.
        if idx > 0 and (lowered[idx - 1].isalnum() or lowered[idx - 1] == "_"):
            continue
        end = idx + len(label)
        if best is None or end > best:
            best = end
    return best


class InvoiceParser:
    """Extract structured data from the plain text of an invoice.

    The parser is deliberately framework-free: it accepts text produced by any
    OCR engine or PDF text layer and performs no I/O of its own.

    >>> text = "Invoice No: A-17\\nTotal Due: 1.250,00"
    >>> inv = InvoiceParser().parse(text)
    >>> inv.invoice_number.value
    'A-17'
    """

    def __init__(self, *, day_first: bool = True, min_confidence: float = 0.0) -> None:
        self.day_first = day_first
        self.min_confidence = min_confidence

    # -- public API ---------------------------------------------------------

    def parse(self, text: str) -> Invoice:
        """Parse ``text`` and return the populated :class:`Invoice`."""
        if not text or not text.strip():
            invoice = Invoice()
            invoice.warnings.append("empty document")
            return invoice

        lines = useful_lines(text)
        normalized = normalize_text(text)

        invoice = Invoice(currency=detect_currency(normalized))

        invoice.invoice_number = self._extract_identifier(lines, "invoice_number")
        invoice.purchase_order = self._extract_identifier(lines, "purchase_order")
        invoice.issue_date = self._extract_date(lines, "issue_date")
        invoice.due_date = self._extract_date(lines, "due_date")
        invoice.vendor_tax_id = self._extract_tax_id(lines)
        invoice.vendor_name = self._extract_vendor(lines)

        for money_field in ("subtotal", "tax", "discount", "shipping", "total"):
            setattr(invoice, money_field, self._extract_amount(lines, money_field))

        invoice.line_items = self.extract_line_items(lines)

        self._reconcile(invoice)
        self._apply_threshold(invoice)
        return invoice

    def extract_line_items(self, lines: list[str]) -> list[LineItem]:
        """Parse the item table, if the document has a recognisable one.

        Rows are detected by column structure: a description followed by at
        least one monetary column. Everything after a totals keyword is ignored.
        """
        items: list[LineItem] = []
        in_table = False

        for line in lines:
            if not in_table:
                if _TABLE_HEADER.search(line):
                    in_table = True
                continue

            if _TABLE_END.match(line):
                break

            item = self._parse_item_row(line)
            if item:
                items.append(item)

        if not in_table:
            # No header: fall back to any row that ends in a money column and
            # carries an explicit quantity hint, which is a strong row signal.
            for line in lines:
                if _TABLE_END.match(line):
                    continue
                if QUANTITY_HINT.search(line):
                    item = self._parse_item_row(line)
                    if item:
                        items.append(item)
        return items

    # -- field extractors ---------------------------------------------------

    def _scan(self, lines: list[str], key: str):
        """Yield ``(line, remainder_after_label, confidence)`` for label hits."""
        labels = LABELS[key]
        for i, line in enumerate(lines):
            end = _label_positions(line, labels)
            if end is None:
                continue
            remainder = line[end:].lstrip(" :\t|-")
            if remainder:
                yield line, remainder, _CONF_LABEL_SAME_LINE
            elif i + 1 < len(lines):
                yield line, lines[i + 1].strip(), _CONF_LABEL_NEXT_LINE

    def _extract_identifier(self, lines: list[str], key: str) -> Field:
        for line, remainder, confidence in self._scan(lines, key):
            token = remainder.split()[0] if remainder.split() else ""
            token = token.strip(".,;:|")
            # An identifier needs at least one digit; pure words are labels.
            if token and any(ch.isdigit() for ch in token):
                return Field(token, confidence, collapse_spaces(line))
        return Field(None)

    def _extract_date(self, lines: list[str], key: str) -> Field:
        for line, remainder, confidence in self._scan(lines, key):
            parsed = parse_date(remainder, day_first=self.day_first)
            if parsed:
                return Field(parsed, confidence, collapse_spaces(line))
        return Field(None)

    def _extract_amount(self, lines: list[str], key: str) -> Field:
        candidates: list[tuple[float, Decimal, str]] = []
        for line, remainder, confidence in self._scan(lines, key):
            if not _is_totals_row(remainder):
                continue
            # Drop rate annotations such as "(ICMS 18%)" so the 18 is not read
            # as the amount, then take the rightmost number: on a totals row
            # the value sits in the last column.
            cleaned = _PERCENTAGE.sub(" ", _PARENTHETICAL.sub(" ", remainder))
            matches = list(AMOUNT.finditer(cleaned))
            if not matches:
                continue
            value = parse_amount(matches[-1].group("value"))
            if value is not None:
                candidates.append((confidence, value, collapse_spaces(line)))

        if not candidates:
            return Field(None)

        # For "total" prefer the largest value among equally confident hits:
        # documents repeat the word and the grand total is the biggest.
        best_confidence = max(c for c, _, _ in candidates)
        tied = [c for c in candidates if c[0] == best_confidence]
        chosen = max(tied, key=lambda c: c[1]) if key == "total" else tied[0]
        return Field(chosen[1], chosen[0], chosen[2])

    def _extract_tax_id(self, lines: list[str]) -> Field:
        for line, remainder, confidence in self._scan(lines, "vendor_tax_id"):
            match = TAX_ID.search(remainder)
            if match:
                digits = re.sub(r"\D", "", match.group(1))
                return Field(digits or match.group(1), confidence, collapse_spaces(line))
        for line in lines:
            match = TAX_ID.search(line)
            if match:
                digits = re.sub(r"\D", "", match.group(1))
                return Field(digits or match.group(1), _CONF_INFERRED, collapse_spaces(line))
        return Field(None)

    def _extract_vendor(self, lines: list[str]) -> Field:
        """Heuristic: the issuer name is the first substantial header line.

        Skips lines that are dominated by digits or that are themselves labels.
        """
        for line in lines[:8]:
            candidate = collapse_spaces(line)
            if len(candidate) < 3 or len(candidate) > 80:
                continue
            if EMAIL.search(candidate) or TAX_ID.search(candidate):
                continue
            letters = sum(ch.isalpha() for ch in candidate)
            digits = sum(ch.isdigit() for ch in candidate)
            if letters < 3 or digits > letters:
                continue
            if _label_positions(candidate, LABELS["invoice_number"]) is not None:
                continue
            if candidate.lower().startswith(("invoice", "fatura", "nota fiscal", "bill to")):
                continue
            return Field(candidate, _CONF_INFERRED, candidate)
        return Field(None)

    # -- item rows ----------------------------------------------------------

    def _parse_item_row(self, line: str) -> LineItem | None:
        columns = split_columns(line)
        if len(columns) < 2:
            return None

        description = columns[0]
        if not any(ch.isalpha() for ch in description):
            return None

        numeric: list[Decimal] = []
        for column in columns[1:]:
            match = AMOUNT.fullmatch(column.strip()) or AMOUNT.search(column)
            if match:
                value = parse_amount(match.group("value"))
                if value is not None:
                    numeric.append(value)

        if not numeric:
            return None

        quantity = Decimal(1)
        unit_price: Decimal | None = None
        amount = numeric[-1]

        hint = QUANTITY_HINT.search(line)
        if hint:
            parsed_qty = parse_amount(hint.group("qty"))
            if parsed_qty:
                quantity = parsed_qty

        if len(numeric) >= 3:
            # qty, unit price, amount
            quantity = numeric[0] if not hint else quantity
            unit_price = numeric[-2]
        elif len(numeric) == 2:
            # Either (qty, amount) or (unit price, amount).
            first = numeric[0]
            if first == first.to_integral_value() and first <= 1000 and amount >= first:
                quantity = first if not hint else quantity
                unit_price = (amount / quantity).quantize(Decimal("0.01")) if quantity else None
            else:
                unit_price = first

        return LineItem(
            description=description,
            quantity=quantity,
            unit_price=unit_price,
            amount=amount,
        )

    # -- post-processing ----------------------------------------------------

    def _reconcile(self, invoice: Invoice) -> None:
        """Fill gaps from arithmetic and record disagreements as warnings."""
        items_total = sum(
            (item.amount for item in invoice.line_items if item.amount is not None),
            Decimal(0),
        )

        if not invoice.subtotal and items_total:
            invoice.subtotal = Field(items_total, _CONF_INFERRED, "sum of line items")

        if not invoice.total and invoice.subtotal:
            derived = Decimal(invoice.subtotal.value)
            for part, sign in ((invoice.tax, 1), (invoice.shipping, 1), (invoice.discount, -1)):
                if part:
                    derived += sign * Decimal(part.value)
            invoice.total = Field(derived, _CONF_INFERRED, "derived from subtotal")

        if not invoice.tax and invoice.total and invoice.subtotal:
            difference = Decimal(invoice.total.value) - Decimal(invoice.subtotal.value)
            if difference > 0:
                invoice.tax = Field(difference, _CONF_INFERRED, "total minus subtotal")

        if invoice.total and invoice.subtotal and not invoice.is_balanced:
            invoice.warnings.append(
                f"totals do not reconcile: subtotal {invoice.subtotal.value} "
                f"vs total {invoice.total.value}"
            )

        if items_total and invoice.subtotal:
            if abs(items_total - Decimal(invoice.subtotal.value)) > Decimal("0.02"):
                invoice.warnings.append(
                    f"line items sum to {items_total}, subtotal says {invoice.subtotal.value}"
                )

        for item in invoice.line_items:
            if not item.is_consistent():
                invoice.warnings.append(f"inconsistent row: {item.description!r}")

        if invoice.issue_date and invoice.due_date:
            if invoice.due_date.value < invoice.issue_date.value:
                invoice.warnings.append("due date precedes issue date")

    def _apply_threshold(self, invoice: Invoice) -> None:
        if self.min_confidence <= 0:
            return
        for name in (
            "invoice_number", "issue_date", "due_date", "vendor_name",
            "vendor_tax_id", "purchase_order", "subtotal", "tax",
            "discount", "shipping", "total",
        ):
            current: Field = getattr(invoice, name)
            if current and current.confidence < self.min_confidence:
                setattr(invoice, name, Field(None))


def parse_invoice(text: str, *, day_first: bool = True) -> Invoice:
    """Convenience wrapper around :class:`InvoiceParser`."""
    return InvoiceParser(day_first=day_first).parse(text)
