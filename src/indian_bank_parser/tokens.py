"""Low-level recognisers for dates and amounts in Indian bank statements."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

_MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*"

#: Any date format seen on Indian statements. Day always comes first.
DATE = (
    r"(?:\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}"          # 01/04/2026, 01-04-26, 01.04.2026
    rf"|\d{{1,2}}[\s\-]{_MON}[\s\-,]*\d{{2,4}})"      # 01-Apr-2026, 1 Apr 2026, 01 April, 2026
)
DATE_RE = re.compile(rf"(?<![\d/\-.]){DATE}(?![\d])", re.IGNORECASE)
LEADING_DATE_RE = re.compile(rf"^\s*(?:\d+\s+)?({DATE})(?![\d])", re.IGNORECASE)

#: Amount with exactly two decimals, Indian (1,23,456.78) or western grouping,
#: optionally followed by a Cr/Dr marker such as "Cr", "DR", "(Dr)".
_NUM = r"-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}"
_SUF = r"\(?(?:Cr|Dr|CR|DR|cr|dr)\)?\.?"
TAIL_AMOUNT_RE = re.compile(rf"(?:^|(?<=\s))(?P<num>{_NUM})(?:\s*(?P<suf>{_SUF}))?\s*$")
TAIL_DASH_RE = re.compile(r"(?:^|(?<=\s))-\s*$")
AMOUNT_RE = re.compile(rf"(?<![\d.,])(?P<num>{_NUM})(?![\d.])(?:\s*(?P<suf>{_SUF}))?")


def parse_date(text: str) -> Optional[date]:
    """Parse a day-first date string. Returns None if it is not a valid date."""
    s = text.strip().replace(",", " ")
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", s)
    if m:
        d, mo, y = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[\s\-]+([A-Za-z]+)[\s\-]+(\d{2,4})", s)
        if not m:
            return None
        d, y = int(m.group(1)), int(m.group(3))
        mo = MONTHS.get(m.group(2)[:3].lower())
        if mo is None:
            return None
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_amount(num: str) -> Decimal:
    try:
        return Decimal(num.replace(",", ""))
    except InvalidOperation as e:  # pragma: no cover - regex guarantees format
        raise ValueError(f"not an amount: {num!r}") from e


def suffix_side(suf: Optional[str]) -> Optional[str]:
    """Map a Cr/Dr marker to 'CR' or 'DR'."""
    if not suf:
        return None
    s = suf.strip("().").upper()
    return s if s in ("CR", "DR") else None


def split_tail_amounts(line: str, max_amounts: int = 4):
    """Strip trailing amounts off a line.

    Returns (rest_of_line, [(Decimal|None, side|None), ...]) with amounts in
    left-to-right order. A lone "-" counts as an empty column (None).
    """
    rest = line.rstrip()
    found = []
    # Some layouts (e.g. Axis "Init. Br") end with a short branch code after
    # the balance. Drop it if what comes before it is an amount.
    m = re.search(r"\s+\d{1,5}$", rest)
    if m and TAIL_AMOUNT_RE.search(rest[: m.start()]):
        rest = rest[: m.start()]
    while len(found) < max_amounts:
        m = TAIL_AMOUNT_RE.search(rest)
        if m:
            found.append((parse_amount(m.group("num")), suffix_side(m.group("suf"))))
            rest = rest[: m.start()].rstrip()
            continue
        if found:  # only treat "-" as a blank column once we are inside the amounts
            m = TAIL_DASH_RE.search(rest)
            if m:
                found.append((None, None))
                rest = rest[: m.start()].rstrip()
                continue
        break
    found.reverse()
    return rest, found
