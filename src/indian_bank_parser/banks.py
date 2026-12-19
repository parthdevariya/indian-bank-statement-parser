"""Bank detection and transaction channel classification."""

from __future__ import annotations

import re

#: bank code -> (display name, IFSC prefix, name patterns)
BANKS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "HDFC": ("HDFC Bank", "HDFC0", (r"\bHDFC\s+BANK\b",)),
    "ICICI": ("ICICI Bank", "ICIC0", (r"\bICICI\s+BANK\b",)),
    "SBI": ("State Bank of India", "SBIN0", (r"\bSTATE\s+BANK\s+OF\s+INDIA\b",)),
    "AXIS": ("Axis Bank", "UTIB0", (r"\bAXIS\s+BANK\b",)),
    "KOTAK": ("Kotak Mahindra Bank", "KKBK0", (r"\bKOTAK\s+MAHINDRA\b", r"\bKOTAK\s+BANK\b")),
    "YES": ("Yes Bank", "YESB0", (r"\bYES\s+BANK\b",)),
    "IDFC": ("IDFC FIRST Bank", "IDFB0", (r"\bIDFC\s+FIRST\b",)),
    "INDUSIND": ("IndusInd Bank", "INDB0", (r"\bINDUSIND\b",)),
    "PNB": ("Punjab National Bank", "PUNB0", (r"\bPUNJAB\s+NATIONAL\s+BANK\b",)),
    "BOB": ("Bank of Baroda", "BARB0", (r"\bBANK\s+OF\s+BARODA\b",)),
    "CANARA": ("Canara Bank", "CNRB0", (r"\bCANARA\s+BANK\b",)),
    "UNION": ("Union Bank of India", "UBIN0", (r"\bUNION\s+BANK\s+OF\s+INDIA\b",)),
}

#: Banks whose real statement layouts are covered by the test suite.
TESTED_LAYOUTS = ("HDFC", "ICICI", "SBI", "AXIS", "KOTAK")

IFSC_RE = re.compile(r"\b([A-Z]{4})0([A-Z0-9]{6})\b")


def detect_bank(text: str) -> str:
    """Return a bank code such as 'HDFC', or 'UNKNOWN'.

    The IFSC code is checked first because it is the most reliable signal;
    bank names often also appear in narrations (e.g. a transfer *to* HDFC).
    """
    upper = text.upper()
    for m in IFSC_RE.finditer(upper):
        prefix = m.group(1) + "0"
        for code, (_, ifsc_prefix, _) in BANKS.items():
            if prefix == ifsc_prefix:
                return code
    # Fall back to the name that appears earliest (usually the letterhead).
    best, best_pos = "UNKNOWN", len(upper) + 1
    for code, (_, _, patterns) in BANKS.items():
        for p in patterns:
            m = re.search(p, upper)
            if m and m.start() < best_pos:
                best, best_pos = code, m.start()
    return best


def find_ifsc(text: str) -> str | None:
    known = {v[1] for v in BANKS.values()}
    for m in IFSC_RE.finditer(text.upper()):
        if m.group(1) + "0" in known:
            return m.group(0)
    return None


# Order matters: the first match wins.
_CHANNELS: tuple[tuple[str, str], ...] = (
    ("UPI", r"\bUPI\b|UPI[/\-]|@\w*(?:ybl|okaxis|oksbi|okhdfcbank|okicici|paytm|upi)\b"),
    ("NEFT", r"\bNEFT\b"),
    ("RTGS", r"\bRTGS\b"),
    ("IMPS", r"\bIMPS\b|\bMMT\b"),
    ("ATM", r"\bATM\b|\bNWD\b|\bATW\b|CASH\s*WDL"),
    ("CARD", r"\bPOS\b|\bECOM\b|DEBIT\s*CARD|\bVPS\b|\bIPS\b|\bPCD\b"),
    ("NACH", r"\bNACH\b|\bECS\b|\bACH\b|AUTO\s*DEBIT|\bSI\b"),
    ("CHEQUE", r"\bCHQ\b|\bCHEQUE\b|\bCLG\b|\bCLEARING\b"),
    ("CASH", r"CASH\s*DEP|\bBY\s+CASH\b|CASH\s+DEPOSIT"),
    ("INTEREST", r"\bINT(?:EREST)?\.?\s*(?:PD|PAID|CREDIT|CR)\b|\bINTEREST\b"),
    ("CHARGES", r"\bCHARGES?\b|\bCHRG|\bFEE\b|\bGST\b|\bSMS\s*ALERT|\bAMC\b|\bPENALTY\b"),
    ("SALARY", r"\bSALARY\b|\bSAL\b"),
    ("TRANSFER", r"\bTRANSFER\b|\bTRF\b|\bFT\b|\bIFT\b|\bINB\b|\bNETBANKING\b"),
)
_CHANNEL_RES = tuple((name, re.compile(p, re.IGNORECASE)) for name, p in _CHANNELS)


def classify_channel(description: str) -> str:
    """Guess the payment channel (UPI, NEFT, ATM, CARD, ...) from a narration."""
    for name, rx in _CHANNEL_RES:
        if rx.search(description):
            return name
    return "OTHER"


_CREDIT_HINTS = re.compile(
    r"\bCR\b|/CR/|\bCREDIT\b|\bDEPOSIT\b|\bREFUND\b|\bREVERSAL\b|\bINT(?:EREST)?\.?\s*(?:PD|PAID)\b"
    r"|\bSALARY\b|\bBY\s+(?:CASH|TRANSFER|CLG)\b|\bRECEIVED\b|\bCASHBACK\b",
    re.IGNORECASE,
)


def looks_like_credit(description: str) -> bool:
    return bool(_CREDIT_HINTS.search(description))
