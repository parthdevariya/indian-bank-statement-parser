"""Turn statement text (or a PDF) into a :class:`Statement`.

The parser does not depend on exact column positions. Every Indian bank
statement row has the same shape once it is read as text::

    <date> <narration ...> [ref] [value date] <amount> [amount] <balance>

So the parser finds rows that start with a date, peels the amounts off the
end, and treats the last amount as the running balance. Whether a row is a
debit or a credit is read from an explicit Dr/Cr marker when there is one,
and otherwise worked out from how the balance moved. That makes it robust to
layout changes that break column-coordinate parsers.
"""

from __future__ import annotations

import re
from decimal import Decimal
from os import PathLike
from typing import Iterable, Optional, Union

from .banks import classify_channel, detect_bank, find_ifsc, looks_like_credit
from .models import Statement, Transaction
from .tokens import (
    AMOUNT_RE,
    DATE,
    DATE_RE,
    LEADING_DATE_RE,
    parse_amount,
    parse_date,
    split_tail_amounts,
    suffix_side,
)

PathOrFile = Union[str, "PathLike[str]", object]

_OPENING_ROW = re.compile(r"\b(?:OPENING\s+BAL(?:ANCE)?|B/F|BROUGHT\s+FORWARD|BAL(?:ANCE)?\s+B/F)\b", re.I)
_CLOSING_ROW = re.compile(r"\b(?:CLOSING\s+BAL(?:ANCE)?|C/F|CARRIED\s+FORWARD)\b", re.I)
_SKIP_LINE = re.compile(
    r"^\s*(?:page\s*\d+|page\s+no|statement\s+of\s+account|account\s+statement|"
    r"date\s+(?:narration|particulars|description|transaction|remarks)|"
    r"txn\s+date|tran\s+date|value\s+date|s\.?\s*no\b|sl\.?\s*no\b|"
    r"\*+\s*end\s+of\s+statement|this\s+is\s+(?:a\s+)?(?:computer|system)\s+generated|"
    r"generated\s+on|registered\s+office|customer\s+care|contents\s+of\s+this\s+statement)",
    re.I,
)
_ACCOUNT_RE = re.compile(
    r"(?:A/?C(?:COUNT)?|ACCOUNT)\s*(?:NO\.?|NUMBER|#)?\s*[:\-]?\s*([0-9Xx*]{9,20})", re.I)
_PERIOD_RE = re.compile(
    rf"(?:FROM|PERIOD)\s*:?\s*({DATE})\s*(?:TO|-|–)\s*:?\s*({DATE})", re.I)
_OPEN_BAL_RE = re.compile(
    rf"(?:OPENING[ \t]+BAL(?:ANCE)?|BALANCE[ \t]+AS[ \t]+ON[ \t]+{DATE})[ \t]*"
    r"(?:\(?INR\)?|RS\.?|₹)?[ \t]*[:\-]?[ \t]*", re.I)
_CLOSE_BAL_RE = re.compile(
    r"CLOSING[ \t]+BAL(?:ANCE)?[ \t]*(?:\(?INR\)?|RS\.?|₹)?[ \t]*[:\-]?[ \t]*", re.I)
_FOOTER_RE = re.compile(
    r"^\W*(?:total\b|grand\s+total|transaction\s+total|statement\s+summary|"
    r"opening\s+balance\s+\D*closing|dr\s+count|cr\s+count|this\s+is\s+(?:a\s+)?(?:computer|system)|"
    r"end\s+of\s+statement|\d+\s*/\s*\d+$)", re.I)

_TOL = Decimal("0.01")


class ParseError(Exception):
    """Raised when a document cannot be read as a bank statement."""


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def parse_pdf(source: PathOrFile, password: Optional[str] = None, bank: Optional[str] = None,
              mask_account: bool = True) -> Statement:
    """Parse a text-based PDF statement.

    :param source: path or binary file object.
    :param password: for password-protected statements (often your customer ID
        or date of birth, depending on the bank).
    :param bank: force a bank code (e.g. ``"HDFC"``) instead of auto-detecting.
    :param mask_account: show only the last 4 digits of the account number.
    """
    try:
        import pdfplumber
    except ImportError as e:  # pragma: no cover
        raise ImportError("pdfplumber is required: pip install pdfplumber") from e

    pages: list[str] = []
    try:
        with pdfplumber.open(source, password=password or "") as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text(x_tolerance=1.5, y_tolerance=3) or "")
    except Exception as e:  # pdfminer raises several types for bad passwords
        names = " ".join(type(x).__name__ for x in (e, *getattr(e, "args", ())))
        if "Password" in names or "password" in str(e).lower():
            raise ParseError("The PDF is password-protected. Pass password=... "
                             "(often your customer ID or date of birth).") from e
        raise ParseError(f"Could not open PDF: {e}") from e

    text = "\n".join(pages)
    if not text.strip():
        raise ParseError("No text found in the PDF. It is probably a scanned image; "
                         "run OCR first (e.g. `ocrmypdf in.pdf out.pdf`) and parse the output.")
    return parse_text(text, bank=bank, mask_account=mask_account)


def parse_text(text: str, bank: Optional[str] = None, mask_account: bool = True) -> Statement:
    """Parse statement text that has already been extracted from a PDF/CSV/email."""
    st = Statement()
    st.bank = (bank or detect_bank(text)).upper()
    st.ifsc = find_ifsc(text)
    _read_header(text, st, mask_account)

    rows = list(_iter_rows(text.splitlines(), st))
    _resolve_directions(rows, st)
    st.transactions = [r.txn for r in rows]
    _finish(st)
    return st


# --------------------------------------------------------------------------- #
# Header / metadata
# --------------------------------------------------------------------------- #
def _read_header(text: str, st: Statement, mask_account: bool) -> None:
    m = _ACCOUNT_RE.search(text)
    if m:
        acct = m.group(1)
        st.account_number = ("X" * max(len(acct) - 4, 0) + acct[-4:]) if mask_account else acct
    m = _PERIOD_RE.search(text)
    if m:
        st.period_from, st.period_to = parse_date(m.group(1)), parse_date(m.group(2))
    st.opening_balance = _labelled_amount(_OPEN_BAL_RE, text)
    st.closing_balance = _labelled_amount(_CLOSE_BAL_RE, text)
    _read_summary_table(text, st)


def _read_summary_table(text: str, st: Statement) -> None:
    """Summary tables put labels on one line and values on the next, e.g. HDFC:

        Opening Balance  Dr Count  Cr Count  Debits  Credits  Closing Bal
        48,250.75        9         3         62,159.20  3,66,062.00  3,52,153.55
    """
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        if re.search(r"OPENING\s+BAL", line, re.I) and re.search(r"CLOSING\s+BAL", line, re.I) \
                and not AMOUNT_RE.search(line):
            amts = list(AMOUNT_RE.finditer(lines[i + 1]))
            if len(amts) >= 2:
                if st.opening_balance is None:
                    st.opening_balance = parse_amount(amts[0].group("num"))
                if st.closing_balance is None:
                    st.closing_balance = parse_amount(amts[-1].group("num"))
            return


def _labelled_amount(label: re.Pattern, text: str) -> Optional[Decimal]:
    for m in label.finditer(text):
        a = AMOUNT_RE.match(text, m.end())
        if a:
            v = parse_amount(a.group("num"))
            return -v if suffix_side(a.group("suf")) == "DR" else v
    return None


# --------------------------------------------------------------------------- #
# Row extraction
# --------------------------------------------------------------------------- #
class _Row:
    __slots__ = ("txn", "amounts")

    def __init__(self, txn: Transaction, amounts):
        self.txn = txn
        self.amounts = amounts  # [(Decimal|None, side|None), ...], balance last


def _iter_rows(lines: Iterable[str], st: Statement):
    """Yield _Row objects; continuation lines are folded into the narration."""
    current: Optional[_Row] = None
    for raw in lines:
        line = raw.strip()
        if not line or _SKIP_LINE.match(line):
            continue

        if _FOOTER_RE.match(line):
            if current is not None:
                yield current
                current = None
            continue

        lead = LEADING_DATE_RE.match(line)
        d = parse_date(lead.group(1)) if lead else None
        if d is None:
            # Not a new row. Either a wrapped narration or the amounts for a
            # row whose narration spilled onto several lines.
            if current is not None:
                rest, amts = split_tail_amounts(line)
                if amts and not current.amounts:
                    current.amounts = amts
                    if rest:
                        current.txn.description += " " + rest
                elif not amts:
                    current.txn.description += " " + line
            continue

        body = line[lead.end():].strip()
        rest, amts = split_tail_amounts(body)

        # Opening / closing balance rows carry a balance but are not transactions.
        if _OPENING_ROW.search(rest) and len([a for a in amts if a[0] is not None]) <= 1:
            if amts and st.opening_balance is None:
                st.opening_balance = _signed(amts[-1])
            current = None
            continue
        if _CLOSING_ROW.search(rest) and len([a for a in amts if a[0] is not None]) <= 1:
            if amts and st.closing_balance is None:
                st.closing_balance = _signed(amts[-1])
            current = None
            continue

        rest, value_date = _pull_value_date(rest)
        rest = re.sub(r"^-\s+", "", rest)
        if current is not None:
            yield current
        current = _Row(Transaction(date=d, description=rest, value_date=value_date), amts)
    if current is not None:
        yield current


_VD_START = re.compile(rf"^({DATE})(?![\d])\s*", re.I)
_VD_END = re.compile(rf"(?:^|\s)({DATE})$", re.I)


def _pull_value_date(text: str):
    """Take a second (value) date off the start or end of the narration.

    Dates in the middle of a narration (e.g. "INT.PD 01-04-2026 TO 30-04-2026")
    belong to the narration and are left alone.
    """
    for rx in (_VD_START, _VD_END):
        m = rx.search(text)
        if m:
            vd = parse_date(m.group(1))
            if vd:
                return (text[: m.start()] + " " + text[m.end():]).strip(), vd
    return text, None


def _signed(a) -> Optional[Decimal]:
    v, side = a
    if v is None:
        return None
    return -v if side == "DR" else v


# --------------------------------------------------------------------------- #
# Debit / credit resolution
# --------------------------------------------------------------------------- #
def _resolve_directions(rows: list[_Row], st: Statement) -> None:
    # Drop rows with no amounts at all (usually stray text that began with a date).
    kept = [r for r in rows if r.amounts and r.amounts[-1][0] is not None]
    dropped = len(rows) - len(kept)
    if dropped:
        st.warnings.append(f"Skipped {dropped} line(s) that started with a date but had no amounts.")
    rows[:] = kept
    if not rows:
        st.warnings.append("No transactions found.")
        return

    for r in rows:
        r.txn.balance = _signed(r.amounts[-1])

    # Some exports list newest first. Detect that from the balance chain.
    if len(rows) >= 3 and _chain_score(rows, reverse=True) > _chain_score(rows, reverse=False):
        rows.reverse()
        st.warnings.append("Rows were in reverse date order; re-ordered oldest first.")

    prev_bal = st.opening_balance
    for r in rows:
        _resolve_one(r, prev_bal)
        prev_bal = r.txn.balance

    for r in rows:
        r.txn.channel = classify_channel(r.txn.description)


def _txn_amounts(r: _Row):
    return [a for a in r.amounts[:-1] if a[0] is not None]


def _chain_score(rows: list[_Row], reverse: bool) -> int:
    """Count rows whose balance moved by exactly their amount, in a given order."""
    seq = rows[::-1] if reverse else rows
    score = 0
    for prev, cur in zip(seq, seq[1:]):
        amts = _txn_amounts(cur)
        if not amts or prev.txn.balance is None or cur.txn.balance is None:
            continue
        delta = abs(cur.txn.balance - prev.txn.balance)
        if any(abs(delta - a[0]) < _TOL for a in amts):
            score += 1
    return score


def _resolve_one(r: _Row, prev_bal: Optional[Decimal]) -> None:
    t = r.txn
    amts = r.amounts[:-1]
    present = [a for a in amts if a[0] is not None and a[0] != 0]

    # 1. Explicit Dr/Cr marker on the transaction amount.
    for v, side in present:
        if side == "DR":
            t.debit = v
            return
        if side == "CR":
            t.credit = v
            return

    # 2. Two columns (withdrawal, deposit) with one of them blank or zero.
    if len(amts) >= 2 and len(present) == 1:
        idx = amts.index(present[0])
        v = present[0][0]
        if idx == len(amts) - 2:
            t.debit = v
        else:
            t.credit = v
        _check_against_balance(t, prev_bal)
        return

    if not present:
        return
    v = present[-1][0]

    # 3. One amount: let the running balance decide.
    if prev_bal is not None and t.balance is not None:
        if abs(prev_bal - v - t.balance) < _TOL:
            t.debit = v
            return
        if abs(prev_bal + v - t.balance) < _TOL:
            t.credit = v
            return

    # 4. No usable balance (first row without an opening balance): keywords.
    t.inferred = True
    if looks_like_credit(t.description):
        t.credit = v
    else:
        t.debit = v


def _check_against_balance(t: Transaction, prev_bal: Optional[Decimal]) -> None:
    """If the balance says the column guess was wrong, swap it."""
    if prev_bal is None or t.balance is None:
        return
    if t.debit is not None and abs(prev_bal + t.debit - t.balance) < _TOL \
            and abs(prev_bal - t.debit - t.balance) >= _TOL:
        t.credit, t.debit, t.inferred = t.debit, None, True
    elif t.credit is not None and abs(prev_bal - t.credit - t.balance) < _TOL \
            and abs(prev_bal + t.credit - t.balance) >= _TOL:
        t.debit, t.credit, t.inferred = t.credit, None, True


# --------------------------------------------------------------------------- #
# Finishing touches
# --------------------------------------------------------------------------- #
def _finish(st: Statement) -> None:
    txns = st.transactions
    if not txns:
        return
    first = txns[0]
    if st.opening_balance is None and first.balance is not None and not first.inferred:
        st.opening_balance = first.balance - first.amount
    if st.closing_balance is None:
        st.closing_balance = txns[-1].balance
    if st.period_from is None:
        st.period_from = min(t.date for t in txns)
    if st.period_to is None:
        st.period_to = max(t.date for t in txns)
    for t in txns:
        t.description = re.sub(r"\s{2,}", " ", t.description).strip()

    # Balance-chain audit: flags rows the parser may have misread.
    prev = st.opening_balance
    bad = 0
    for t in txns:
        if prev is not None and t.balance is not None and abs(prev + t.amount - t.balance) >= _TOL:
            bad += 1
        prev = t.balance
    if bad:
        st.warnings.append(f"{bad} row(s) do not match the running balance; check them by hand.")
    if st.reconciles is False:
        st.warnings.append("Opening balance + credits - debits does not equal the closing balance.")
