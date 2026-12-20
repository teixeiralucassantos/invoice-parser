"""Regular expressions and keyword tables used to locate invoice fields.

Kept separate from the extraction logic so that locale-specific vocabulary can be
extended without touching the parsing algorithms.
"""

from __future__ import annotations

import re
from typing import Final

# --- Monetary values -------------------------------------------------------

# Matches 1.234,56 / 1,234.56 / 1234.56 / 1234
AMOUNT: Final = re.compile(
    r"""
    (?<![\w.,])                 # not glued to a word or another number
    (?P<value>
        \d{1,3}(?:[.\s]\d{3})+,\d{2}    # 1.234.567,89  (pt-BR / eu)
      | \d{1,3}(?:,\d{3})+\.\d{2}       # 1,234,567.89  (en-US)
      | \d+,\d{2}                       # 1234,56
      | \d+\.\d{2}                      # 1234.56
      | \d+                             # 1234
    )
    (?![\w.,]*\d)
    """,
    re.VERBOSE,
)

CURRENCY_SYMBOLS: Final[dict[str, str]] = {
    "R$": "BRL",
    "US$": "USD",
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
}

CURRENCY_CODES: Final = re.compile(r"\b(BRL|USD|EUR|GBP|JPY|CAD|AUD|CHF|ARS|MXN)\b")

# --- Dates -----------------------------------------------------------------

DATE_PATTERNS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "dmy_or_mdy"),
    (re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\b"), "dmy_or_mdy"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2})\b"), "dmy_short"),
)

MONTH_NAMES: Final[dict[str, int]] = {
    "jan": 1, "january": 1, "janeiro": 1,
    "feb": 2, "february": 2, "fev": 2, "fevereiro": 2,
    "mar": 3, "march": 3, "marco": 3, "março": 3,
    "apr": 4, "april": 4, "abr": 4, "abril": 4,
    "may": 5, "mai": 5, "maio": 5,
    "jun": 6, "june": 6, "junho": 6,
    "jul": 7, "july": 7, "julho": 7,
    "aug": 8, "august": 8, "ago": 8, "agosto": 8,
    "sep": 9, "sept": 9, "september": 9, "set": 9, "setembro": 9,
    "oct": 10, "october": 10, "out": 10, "outubro": 10,
    "nov": 11, "november": 11, "novembro": 11,
    "dec": 12, "december": 12, "dez": 12, "dezembro": 12,
}

TEXTUAL_DATE: Final = re.compile(
    r"\b(\d{1,2})\s+(?:de\s+)?([A-Za-zçãéêó]{3,12})\.?\s+(?:de\s+)?(\d{4})\b",
    re.IGNORECASE,
)

# --- Field label vocabulary ------------------------------------------------
# Each entry maps a canonical field to the labels that may precede its value.

LABELS: Final[dict[str, tuple[str, ...]]] = {
    "invoice_number": (
        "invoice number", "invoice no", "invoice #", "invoice",
        "nota fiscal", "nf-e", "nfe", "numero da nota", "nº", "no.",
        "bill number", "document number", "doc no",
    ),
    "issue_date": (
        "invoice date", "issue date", "issued on", "date of issue", "date",
        "data de emissao", "data de emissão", "data da nota", "emissao", "emissão",
    ),
    "due_date": (
        "due date", "payment due", "pay by", "vencimento",
        "data de vencimento", "due on",
    ),
    "subtotal": (
        "subtotal", "sub total", "net amount", "valor dos produtos",
        "total liquido", "total líquido", "amount before tax",
    ),
    "tax": (
        "tax", "vat", "gst", "sales tax", "icms", "iss", "ipi",
        "imposto", "impostos", "tax amount",
    ),
    "discount": ("discount", "desconto", "abatimento"),
    "shipping": ("shipping", "freight", "frete", "delivery"),
    "total": (
        "total due", "amount due", "grand total", "total amount",
        "balance due", "valor total", "total geral", "total a pagar", "total",
    ),
    "vendor_tax_id": (
        "cnpj", "cpf", "tax id", "vat number", "ein", "abn", "nif",
    ),
    "purchase_order": ("purchase order", "po number", "po #", "pedido", "oc"),
}

# Brazilian CNPJ / CPF and generic VAT identifiers.
TAX_ID = re.compile(
    r"\b(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}"      # CNPJ
    r"|\d{3}\.?\d{3}\.?\d{3}-?\d{2}"               # CPF
    r"|[A-Z]{2}\d{8,12})\b"                        # EU VAT-ish
)

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")

# Line-item rows: description followed by qty, unit price and amount.
ITEM_ROW: Final = re.compile(
    r"""
    ^\s*
    (?P<description>.+?\S)
    \s{2,}|\t                      # at least two spaces separate the columns
    """,
    re.VERBOSE,
)

QUANTITY_HINT: Final = re.compile(
    r"\b(?P<qty>\d+(?:[.,]\d+)?)\s*(?:x|un|unid|pcs|pç|pc|kg|hrs?|hours?|each)\b",
    re.IGNORECASE,
)

NOISE_LINES: Final = re.compile(
    r"^[\s\-_=*.|#~]*$|^page\s+\d+(\s+of\s+\d+)?$|^pagina\s+\d+",
    re.IGNORECASE,
)
