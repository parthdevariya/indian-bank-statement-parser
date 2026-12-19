"""Command line: ``bank-parse statement.pdf --format csv -o out.csv``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .parser import ParseError, parse_pdf


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="bank-parse",
        description="Convert an Indian bank statement PDF to CSV or JSON. Runs fully offline.")
    p.add_argument("pdf", type=Path, help="statement PDF")
    p.add_argument("-f", "--format", choices=["csv", "json", "summary"], default="csv")
    p.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    p.add_argument("-p", "--password", help="PDF password, if the statement is protected")
    p.add_argument("-b", "--bank", help="force bank code (HDFC, ICICI, SBI, AXIS, KOTAK, ...)")
    p.add_argument("--show-account", action="store_true", help="do not mask the account number")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = p.parse_args(argv)

    try:
        st = parse_pdf(a.pdf, password=a.password, bank=a.bank, mask_account=not a.show_account)
    except (ParseError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if a.format == "csv":
        out = st.to_csv()
    elif a.format == "json":
        out = st.to_json()
    else:
        rec = {True: "yes", False: "NO", None: "unknown"}[st.reconciles]
        out = "\n".join([
            f"Bank          {st.bank}",
            f"Account       {st.account_number or '-'}",
            f"Period        {st.period_from} to {st.period_to}",
            f"Transactions  {len(st.transactions)}",
            f"Opening       {st.opening_balance}",
            f"Credits       {st.total_credits}",
            f"Debits        {st.total_debits}",
            f"Closing       {st.closing_balance}",
            f"Reconciles    {rec}",
        ]) + "\n"

    if a.output:
        a.output.write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out)
    for w in st.warnings:
        print(f"warning: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
