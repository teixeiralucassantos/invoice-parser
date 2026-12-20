"""Command line entry point: ``invoice-parser FILE [--json]``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .parser import InvoiceParser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="invoice-parser",
        description="Extract structured fields from invoice text.",
    )
    parser.add_argument("file", type=Path, nargs="?", help="text file; omit to read stdin")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a summary")
    parser.add_argument(
        "--month-first",
        action="store_true",
        help="read ambiguous dates as MM/DD/YYYY (default is DD/MM/YYYY)",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=0.0,
        help="discard fields below this confidence (0..1)",
    )
    return parser


def _summary(invoice) -> str:
    rows = [
        ("Invoice number", invoice.invoice_number),
        ("Issue date", invoice.issue_date),
        ("Due date", invoice.due_date),
        ("Vendor", invoice.vendor_name),
        ("Tax ID", invoice.vendor_tax_id),
        ("Subtotal", invoice.subtotal),
        ("Tax", invoice.tax),
        ("Total", invoice.total),
    ]
    out = [f"Currency: {invoice.currency or 'unknown'}"]
    for label, field in rows:
        if field:
            out.append(f"{label:<16} {field.value}  (confidence {field.confidence:.2f})")
    if invoice.line_items:
        out.append(f"\nLine items ({len(invoice.line_items)}):")
        for item in invoice.line_items:
            out.append(f"  {item.quantity} x {item.description} = {item.amount}")
    out.append(f"\nBalanced: {invoice.is_balanced}")
    for warning in invoice.warnings:
        out.append(f"  warning: {warning}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.file:
        if not args.file.exists():
            print(f"error: no such file: {args.file}", file=sys.stderr)
            return 2
        text = args.file.read_text(encoding="utf-8", errors="replace")
    else:
        text = sys.stdin.read()

    invoice = InvoiceParser(
        day_first=not args.month_first,
        min_confidence=args.min_confidence,
    ).parse(text)

    if args.json:
        print(json.dumps(invoice.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(_summary(invoice))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
