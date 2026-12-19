"""Parse a statement, check it, and print a monthly spend summary by channel.

    python examples/quickstart.py examples/samples/hdfc_sample.pdf
"""

import sys
from collections import defaultdict
from decimal import Decimal

from indian_bank_parser import parse_pdf

st = parse_pdf(sys.argv[1] if len(sys.argv) > 1 else "examples/samples/hdfc_sample.pdf")

print(f"{st.bank} {st.account_number}  {st.period_from} → {st.period_to}")
print(f"{len(st.transactions)} transactions, reconciles: {st.reconciles}")
for w in st.warnings:
    print("warning:", w)

spend = defaultdict(Decimal)
for t in st.transactions:
    if t.debit:
        spend[t.channel] += t.debit

print("\nMoney out by channel")
for channel, total in sorted(spend.items(), key=lambda kv: -kv[1]):
    print(f"  {channel:<10} ₹{total:>12,.2f}")
