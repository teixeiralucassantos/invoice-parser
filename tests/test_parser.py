from datetime import date
from decimal import Decimal

import pytest

from invoice_parser import InvoiceParser, parse_invoice
from invoice_parser.models import LineItem

SIMPLE = """\
ACME Supplies Ltd
123 Market Street
CNPJ: 12.345.678/0001-90

Invoice Number: INV-2024-0042
Invoice Date: 07/03/2024
Due Date: 06/04/2024

Description               Qty    Unit Price    Amount
Blue widget                 2         19,90      39,80
Red widget large            1        149,00     149,00
Shipping handling           1         10,20      10,20

Subtotal:                                       199,00
Tax (ICMS 18%):                                  35,82
Total Due:                                      234,82
"""

US_STYLE = """\
Globex Corporation
Invoice #: 9981
Date of Issue: 03/15/2024
Amount Due: $ 1,299.00
"""


@pytest.fixture
def invoice():
    return parse_invoice(SIMPLE)


def test_invoice_number(invoice):
    assert invoice.invoice_number.value == "INV-2024-0042"
    assert invoice.invoice_number.confidence > 0.9


def test_dates(invoice):
    assert invoice.issue_date.value == date(2024, 3, 7)
    assert invoice.due_date.value == date(2024, 4, 6)


def test_tax_id_digits_only(invoice):
    assert invoice.vendor_tax_id.value == "12345678000190"


def test_vendor_name_is_the_header(invoice):
    assert invoice.vendor_name.value == "ACME Supplies Ltd"


def test_money_fields(invoice):
    assert invoice.subtotal.value == Decimal("199.00")
    assert invoice.tax.value == Decimal("35.82")
    assert invoice.total.value == Decimal("234.82")


def test_totals_reconcile(invoice):
    assert invoice.is_balanced


def test_line_items_are_extracted(invoice):
    assert len(invoice.line_items) == 3
    first = invoice.line_items[0]
    assert first.description == "Blue widget"
    assert first.quantity == Decimal("2")
    assert first.unit_price == Decimal("19.90")
    assert first.amount == Decimal("39.80")


def test_line_item_arithmetic_is_checked(invoice):
    assert all(item.is_consistent() for item in invoice.line_items)


def test_currency_detected_from_symbol():
    assert parse_invoice("Total: R$ 10,00").currency == "BRL"


def test_us_style_document():
    parsed = InvoiceParser(day_first=False).parse(US_STYLE)
    assert parsed.invoice_number.value == "9981"
    assert parsed.issue_date.value == date(2024, 3, 15)
    assert parsed.total.value == Decimal("1299.00")
    assert parsed.currency == "USD"


def test_empty_document_is_reported_not_raised():
    parsed = parse_invoice("")
    assert parsed.total.value is None
    assert "empty document" in parsed.warnings


def test_subtotal_inferred_from_line_items():
    text = """\
Description        Amount
Consulting hours   500,00
Travel             120,00
"""
    parsed = parse_invoice(text)
    assert parsed.subtotal.value == Decimal("620.00")
    assert parsed.subtotal.confidence < 0.5


def test_tax_inferred_from_the_difference():
    parsed = parse_invoice("Subtotal: 100,00\nTotal Due: 118,00")
    assert parsed.tax.value == Decimal("18.00")


def test_unbalanced_totals_raise_a_warning():
    parsed = parse_invoice("Subtotal: 100,00\nTax: 5,00\nTotal Due: 999,00")
    assert not parsed.is_balanced
    assert any("do not reconcile" in w for w in parsed.warnings)


def test_due_before_issue_is_flagged():
    parsed = parse_invoice("Invoice Date: 10/05/2024\nDue Date: 01/05/2024")
    assert any("precedes" in w for w in parsed.warnings)


def test_total_label_does_not_shadow_total_due():
    # "Total Due" is the grand total; the bare "Total" row is the net amount.
    parsed = parse_invoice("Total: 100,00\nTotal Due: 118,00")
    assert parsed.total.value == Decimal("118.00")


def test_min_confidence_drops_inferred_fields():
    parsed = InvoiceParser(min_confidence=0.9).parse("ACME Ltd\nTotal Due: 10,00")
    assert parsed.vendor_name.value is None
    assert parsed.total.value == Decimal("10.00")


def test_to_dict_is_json_safe():
    import json

    payload = parse_invoice(SIMPLE).to_dict()
    text = json.dumps(payload)
    assert "INV-2024-0042" in text
    assert payload["issue_date"]["value"] == "2024-03-07"


class TestLineItem:
    def test_computed_amount(self):
        item = LineItem("x", Decimal(3), Decimal("10.00"))
        assert item.computed_amount() == Decimal("30.00")

    def test_inconsistent_row_detected(self):
        item = LineItem("x", Decimal(3), Decimal("10.00"), Decimal("45.00"))
        assert not item.is_consistent()

    def test_missing_unit_price_is_not_an_inconsistency(self):
        assert LineItem("x", Decimal(3), None, Decimal("45.00")).is_consistent()
