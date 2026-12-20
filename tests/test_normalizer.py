from decimal import Decimal

import pytest

from invoice_parser.normalizer import (
    detect_currency,
    parse_amount,
    repair_digits,
    split_columns,
    useful_lines,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", Decimal("1234.56")),
        ("1,234.56", Decimal("1234.56")),
        ("1234,56", Decimal("1234.56")),
        ("1234.56", Decimal("1234.56")),
        ("R$ 89,90", Decimal("89.90")),
        ("$ 1,299.00", Decimal("1299.00")),
        ("1.234.567,89", Decimal("1234567.89")),
        ("42", Decimal("42.00")),
    ],
)
def test_parse_amount_handles_both_separator_conventions(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "abc", "-", ","])
def test_parse_amount_rejects_non_numeric(raw):
    assert parse_amount(raw) is None


def test_repair_digits_fixes_numeric_runs():
    assert repair_digits("Total: 1O0,OO") == "Total: 100,00"


def test_repair_digits_leaves_words_alone():
    # "Oil" is mostly letters, so it must survive untouched.
    assert repair_digits("Oil filter Ilha") == "Oil filter Ilha"


def test_detect_currency_prefers_explicit_code():
    assert detect_currency("Amount 10.00 BRL") == "BRL"


def test_detect_currency_prefers_longest_symbol():
    # "R$" must win over the bare "$" it contains.
    assert detect_currency("Valor R$ 10,00") == "BRL"


def test_detect_currency_returns_none_when_absent():
    assert detect_currency("Total 100") is None


def test_useful_lines_drops_rulers_and_page_markers():
    text = "Header\n--------\nPage 1 of 3\n\nBody line\n"
    assert useful_lines(text) == ["Header", "Body line"]


def test_split_columns_uses_wide_gaps():
    assert split_columns("Widget A    2    19,90") == ["Widget A", "2", "19,90"]


def test_split_columns_keeps_single_spaces_inside_description():
    assert split_columns("Blue widget large     99,00") == ["Blue widget large", "99,00"]


def test_normalize_strips_byte_order_mark():
    from invoice_parser.normalizer import normalize_text

    assert normalize_text("\ufeffACME Ltd").startswith("ACME")
