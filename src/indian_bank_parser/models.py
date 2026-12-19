"""Data models for parsed bank statements."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Optional


@dataclass
class Transaction:
    """One row of a bank statement."""

    date: date
    description: str
    debit: Optional[Decimal] = None
    credit: Optional[Decimal] = None
    balance: Optional[Decimal] = None
    value_date: Optional[date] = None
    channel: str = "OTHER"
    #: True when debit/credit was worked out from the balance or keywords
    #: rather than read from an explicit Dr/Cr marker or column.
    inferred: bool = False

    @property
    def amount(self) -> Decimal:
        """Signed amount: positive for money in, negative for money out."""
        return (self.credit or Decimal("0")) - (self.debit or Decimal("0"))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, Decimal):
                d[k] = str(v)
            elif isinstance(v, date):
                d[k] = v.isoformat()
        d["amount"] = str(self.amount)
        return d


@dataclass
class Statement:
    """A parsed statement: account details plus transactions."""

    bank: str = "UNKNOWN"
    account_number: Optional[str] = None
    ifsc: Optional[str] = None
    period_from: Optional[date] = None
    period_to: Optional[date] = None
    opening_balance: Optional[Decimal] = None
    closing_balance: Optional[Decimal] = None
    transactions: list[Transaction] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # ---- summaries -------------------------------------------------------
    @property
    def total_debits(self) -> Decimal:
        return sum((t.debit or Decimal("0") for t in self.transactions), Decimal("0"))

    @property
    def total_credits(self) -> Decimal:
        return sum((t.credit or Decimal("0") for t in self.transactions), Decimal("0"))

    @property
    def reconciles(self) -> Optional[bool]:
        """True if opening + credits - debits equals the closing balance.

        Returns None when the opening or closing balance is unknown.
        """
        if self.opening_balance is None or self.closing_balance is None:
            return None
        expected = self.opening_balance + self.total_credits - self.total_debits
        return abs(expected - self.closing_balance) < Decimal("0.01")

    # ---- exports ---------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "bank": self.bank,
            "account_number": self.account_number,
            "ifsc": self.ifsc,
            "period_from": self.period_from.isoformat() if self.period_from else None,
            "period_to": self.period_to.isoformat() if self.period_to else None,
            "opening_balance": _s(self.opening_balance),
            "closing_balance": _s(self.closing_balance),
            "total_debits": str(self.total_debits),
            "total_credits": str(self.total_credits),
            "transaction_count": len(self.transactions),
            "reconciles": self.reconciles,
            "warnings": self.warnings,
            "transactions": [t.to_dict() for t in self.transactions],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def to_csv(self) -> str:
        cols = ["date", "value_date", "description", "channel", "debit", "credit",
                "amount", "balance", "inferred"]
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for t in self.transactions:
            row = t.to_dict()
            w.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in cols})
        return buf.getvalue()

    def to_dataframe(self):
        """Return a pandas DataFrame (needs `pip install indian-bank-statement-parser[pandas]`)."""
        try:
            import pandas as pd
        except ImportError as e:  # pragma: no cover
            raise ImportError("pandas is not installed: pip install "
                              "'indian-bank-statement-parser[pandas]'") from e
        rows = []
        for t in self.transactions:
            rows.append({
                "date": pd.Timestamp(t.date),
                "value_date": pd.Timestamp(t.value_date) if t.value_date else pd.NaT,
                "description": t.description,
                "channel": t.channel,
                "debit": float(t.debit) if t.debit is not None else None,
                "credit": float(t.credit) if t.credit is not None else None,
                "amount": float(t.amount),
                "balance": float(t.balance) if t.balance is not None else None,
                "inferred": t.inferred,
            })
        return pd.DataFrame(rows)


def _s(v: Optional[Decimal]) -> Optional[str]:
    return None if v is None else str(v)
