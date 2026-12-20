"""Typed containers returned by the parser."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Field:
    """A single extracted value together with the evidence that produced it.

    ``confidence`` is a heuristic in ``[0, 1]``: values found next to an explicit
    label score higher than values inferred from position alone.
    """

    value: Any
    confidence: float = 0.0
    source_line: str = ""

    def __bool__(self) -> bool:
        return self.value is not None


@dataclass
class LineItem:
    description: str
    quantity: Decimal = Decimal(1)
    unit_price: Decimal | None = None
    amount: Decimal | None = None

    def computed_amount(self) -> Decimal | None:
        """Amount recomputed from quantity x unit price, when both are known."""
        if self.unit_price is None:
            return None
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"))

    def is_consistent(self, tolerance: Decimal = Decimal("0.02")) -> bool:
        """True when the printed amount agrees with quantity x unit price."""
        computed = self.computed_amount()
        if computed is None or self.amount is None:
            return True
        return abs(computed - self.amount) <= tolerance


@dataclass
class Invoice:
    """Structured result of parsing one invoice document."""

    invoice_number: Field = field(default_factory=lambda: Field(None))
    issue_date: Field = field(default_factory=lambda: Field(None))
    due_date: Field = field(default_factory=lambda: Field(None))
    vendor_name: Field = field(default_factory=lambda: Field(None))
    vendor_tax_id: Field = field(default_factory=lambda: Field(None))
    purchase_order: Field = field(default_factory=lambda: Field(None))
    currency: str | None = None
    subtotal: Field = field(default_factory=lambda: Field(None))
    tax: Field = field(default_factory=lambda: Field(None))
    discount: Field = field(default_factory=lambda: Field(None))
    shipping: Field = field(default_factory=lambda: Field(None))
    total: Field = field(default_factory=lambda: Field(None))
    line_items: list[LineItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_balanced(self) -> bool:
        """Whether subtotal + tax + shipping - discount reconciles with total."""
        if not self.total or not self.subtotal:
            return False
        expected = Decimal(self.subtotal.value)
        for part, sign in ((self.tax, 1), (self.shipping, 1), (self.discount, -1)):
            if part:
                expected += sign * Decimal(part.value)
        return abs(expected - Decimal(self.total.value)) <= Decimal("0.02")

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable view: Decimals become strings, dates ISO strings."""

        def convert(obj: Any) -> Any:
            if isinstance(obj, Decimal):
                return str(obj)
            if isinstance(obj, date):
                return obj.isoformat()
            if isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [convert(v) for v in obj]
            return obj

        return convert(asdict(self))
