"""invoice-parser: turn invoice text into structured, reconciled data.

Accepts plain text from any source (OCR output, a PDF text layer, an email
body) and returns typed fields with per-field confidence plus arithmetic checks.
"""

from .dates import find_all_dates, parse_date
from .models import Field, Invoice, LineItem
from .normalizer import detect_currency, normalize_text, parse_amount, repair_digits
from .parser import InvoiceParser, parse_invoice

__version__ = "0.1.0"

__all__ = [
    "Field",
    "Invoice",
    "InvoiceParser",
    "LineItem",
    "detect_currency",
    "find_all_dates",
    "normalize_text",
    "parse_amount",
    "parse_date",
    "parse_invoice",
    "repair_digits",
]
