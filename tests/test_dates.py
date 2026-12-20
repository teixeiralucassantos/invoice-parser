from datetime import date

import pytest

from invoice_parser.dates import find_all_dates, parse_date


def test_iso_date():
    assert parse_date("Issued 2024-03-07") == date(2024, 3, 7)


def test_day_first_default():
    assert parse_date("03/04/2024") == date(2024, 4, 3)


def test_month_first_when_requested():
    assert parse_date("03/04/2024", day_first=False) == date(2024, 3, 4)


def test_impossible_month_resolves_regardless_of_policy():
    # 25 cannot be a month, so this is the 25th of December either way.
    assert parse_date("25/12/2024", day_first=False) == date(2024, 12, 25)


def test_dotted_format_is_day_first():
    assert parse_date("07.03.2024") == date(2024, 3, 7)


def test_two_digit_year_maps_to_2000s():
    assert parse_date("07/03/24") == date(2024, 3, 7)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("7 de março de 2024", date(2024, 3, 7)),
        ("15 January 2023", date(2023, 1, 15)),
        ("3 Fev. 2022", date(2022, 2, 3)),
    ],
)
def test_textual_months(text, expected):
    assert parse_date(text) == expected


def test_invalid_calendar_date_is_rejected():
    assert parse_date("32/13/2024") is None


def test_no_date_returns_none():
    assert parse_date("no dates in this line") is None


def test_find_all_dates_is_ordered_and_deduplicated():
    text = "Emissao: 01/02/2024\nVencimento: 01/03/2024\nRepeat: 01/02/2024"
    assert find_all_dates(text) == [date(2024, 2, 1), date(2024, 3, 1)]
