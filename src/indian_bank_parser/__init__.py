"""Parse Indian bank statement PDFs into clean, verified transactions.

>>> from indian_bank_parser import parse_pdf
>>> st = parse_pdf("statement.pdf", password="optional")
>>> st.bank, len(st.transactions), st.reconciles
"""

from .banks import BANKS, TESTED_LAYOUTS, classify_channel, detect_bank
from .models import Statement, Transaction
from .parser import ParseError, parse_pdf, parse_text

__all__ = [
    "parse_pdf", "parse_text", "Statement", "Transaction", "ParseError",
    "detect_bank", "classify_channel", "BANKS", "TESTED_LAYOUTS",
]
__version__ = "0.1.0"
