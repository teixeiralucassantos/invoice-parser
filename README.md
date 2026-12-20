# invoice-parser

Turn the raw text of an invoice into structured, arithmetically checked data.

## Problem

Invoice text — whether it comes from an OCR engine, a PDF text layer or an
email body — is positional, noisy and inconsistent across issuers. Downstream
systems need typed fields: an invoice number, dates, totals, line items. Most
available extractors are welded to a particular ERP or OCR vendor, so the
parsing logic cannot be reused or tested on its own.

This library does one thing: text in, structured invoice out. It performs no
I/O, calls no network service and depends on no framework.

## What it does

- **Field extraction** — invoice number, issue and due dates, vendor name,
  tax ID (CNPJ/CPF/VAT), purchase order, subtotal, tax, discount, shipping,
  grand total.
- **Per-field confidence** — a value found next to an explicit label scores
  `0.95`; one taken from the following line scores `0.75`; one inferred from
  position or arithmetic scores `0.45`. Filter with `min_confidence`.
- **Line-item tables** — detects the item table by its header, parses
  description / quantity / unit price / amount columns, and stops at the
  totals block.
- **Arithmetic reconciliation** — fills missing fields from the others
  (subtotal from the item rows, tax from `total - subtotal`) and records a
  warning when the numbers disagree instead of silently returning them.
- **Locale handling** — reads both `1.234,56` and `1,234.56`; resolves
  `DD/MM/YYYY` vs `MM/DD/YYYY` by policy, and automatically when one reading
  is impossible (`25/12` can only be day-first).
- **OCR repair** — fixes letter-for-digit confusions (`1O0` → `100`) only
  inside runs that are already numeric, so words such as `Oil` survive intact.

## Install

```bash
pip install -e ".[dev]"
```

Requires Python 3.10+. No runtime dependencies.

## Usage

```python
from invoice_parser import parse_invoice

text = """\
ACME Supplies Ltd
CNPJ: 12.345.678/0001-90
Invoice Number: INV-2024-0042
Invoice Date: 07/03/2024

Description          Qty   Unit Price   Amount
Blue widget            2        19,90    39,80
Red widget large       1       149,00   149,00

Subtotal:                              188,80
Tax (ICMS 18%):                         33,98
Total Due:                             222,78
"""

invoice = parse_invoice(text)

invoice.invoice_number.value      # 'INV-2024-0042'
invoice.issue_date.value          # datetime.date(2024, 3, 7)
invoice.vendor_tax_id.value       # '12345678000190'
invoice.total.value               # Decimal('222.78')
invoice.is_balanced               # True
len(invoice.line_items)           # 2
invoice.line_items[0].unit_price  # Decimal('19.90')
invoice.warnings                  # []
```

Discard anything that was not explicitly labelled:

```python
from invoice_parser import InvoiceParser

strict = InvoiceParser(min_confidence=0.9).parse(text)
strict.vendor_name.value          # None - the name was positional, not labelled
```

Catch a document whose totals do not add up:

```python
bad = parse_invoice("Subtotal: 100,00\nTax: 5,00\nTotal Due: 999,00")
bad.is_balanced   # False
bad.warnings      # ['totals do not reconcile: subtotal 100.00 vs total 999.00']
```

### Command line

```bash
invoice-parser invoice.txt            # human-readable summary
invoice-parser invoice.txt --json     # machine-readable
cat invoice.txt | invoice-parser      # reads stdin
invoice-parser invoice.txt --month-first --min-confidence 0.7
```

## Architecture

Each stage is independently testable and can be used on its own:

| Module          | Responsibility                                               |
| --------------- | ------------------------------------------------------------ |
| `patterns.py`   | Regexes and the label vocabulary (en + pt-BR). Data only.      |
| `normalizer.py` | Unicode/whitespace cleanup, OCR digit repair, amount parsing, column splitting. |
| `dates.py`      | Date recognition and day/month disambiguation.                 |
| `parser.py`     | Label scanning, line-item table parsing, reconciliation.       |
| `models.py`     | `Invoice`, `LineItem`, `Field` dataclasses and JSON export.    |
| `cli.py`        | Argument handling and output formatting.                       |

```
src/invoice_parser/
    __init__.py      patterns.py   normalizer.py
    dates.py         parser.py     models.py      cli.py
tests/
    test_normalizer.py   test_dates.py   test_parser.py
```

## Tests

```bash
pytest
```

55 tests cover separator conventions, date ambiguity, label shadowing
(`Total` vs `Total Due`), item-row column inference, reconciliation and the
warning paths.

## Known limitations

- **Text only.** Rasterising a PDF or running OCR is out of scope; pair it
  with your own extractor and feed it the text.
- **Layout assumptions.** Line-item parsing expects columns separated by two
  or more spaces (or tabs). Single-space or fully proportional layouts will
  not split reliably.
- **Vendor name is a heuristic** — the first substantial header line. It is
  reported at low confidence on purpose.
- **Vocabulary is English and Brazilian Portuguese.** Other languages need
  entries added to `LABELS` in `patterns.py`.
- **One invoice per call.** Multi-invoice documents must be split first.

## License

MIT — see [LICENSE](LICENSE).
