"""Generate fictional statement PDFs that mimic each bank's real layout.

All names, account numbers and transactions are made up. The layouts follow
the column order, date formats and Dr/Cr conventions of the real statements,
which is what the parser has to cope with.

Run directly to write the samples into ./examples/samples/.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

D = Decimal


@dataclass
class T:
    day: date
    desc: str
    debit: Decimal | None = None
    credit: Decimal | None = None
    ref: str = ""


OPENING = D("48250.75")
START = date(2026, 4, 1)

TXNS = [
    T(START, "UPI/DR/609112345678/SWIGGY/YESB/swiggy@ybl/Food order", debit=D("486.00"), ref="609112345678"),
    T(START + timedelta(1), "NEFT CR-ICIC0000104-ACME EXPORTS PVT LTD-RAHUL MEHTA-CMS4521987", credit=D("1,25,000.00".replace(",", "")), ref="N091265432109"),
    T(START + timedelta(2), "ATM WDL ATM CASH 4521 SG HIGHWAY AHMEDABAD", debit=D("10000.00"), ref="452118"),
    T(START + timedelta(3), "POS 416021XXXXXX1234 RELIANCE SMART SHELA", debit=D("3245.50"), ref="409312"),
    T(START + timedelta(5), "IMPS/P2A/609501234567/RAVI SHAH/HDFC/Rent April 2026 shared flat", debit=D("18500.00"), ref="609501234567"),
    T(START + timedelta(7), "UPI/CR/609712233445/AMIT PATEL/SBIN/amitp@oksbi/Dinner split", credit=D("750.00"), ref="609712233445"),
    T(START + timedelta(10), "NACH DR SBI LIFE INSURANCE CO LTD UMRN SBIN7000123456", debit=D("5400.00"), ref="NACH0412"),
    T(START + timedelta(14), "CHQ PAID 000123 MEHTA TRADERS", debit=D("22000.00"), ref="000123"),
    T(START + timedelta(18), "UPI/DR/610812349876/ELECTRICITY TORRENT POWER/ICIC/torrentpower@icici/Bill", debit=D("2310.00"), ref="610812349876"),
    T(START + timedelta(22), "RTGS CR-HDFC0000001-SUNRISE TEXTILES PVT LTD-INV 2026-041", credit=D("2,40,000.00".replace(",", "")), ref="HDFCR52026042"),
    T(START + timedelta(25), "SMS ALERT CHARGES INCL GST QTR", debit=D("17.70"), ref=""),
    T(START + timedelta(29), "INT.PD 01-04-2026 TO 30-04-2026 SAVINGS", credit=D("312.00"), ref=""),
]


def running():
    bal = OPENING
    out = []
    for t in TXNS:
        bal = bal - (t.debit or 0) + (t.credit or 0)
        out.append((t, bal))
    return out


def inr(v: Decimal) -> str:
    """Indian digit grouping: 1,25,000.00"""
    s = f"{v:.2f}"
    whole, frac = s.split(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + "." + frac


def western(v: Decimal) -> str:
    return f"{v:,.2f}"


CLOSING = running()[-1][1]


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


class Doc:
    def __init__(self, path: Path, land: bool = True):
        self.c = canvas.Canvas(str(path), pagesize=landscape(A4) if land else A4)
        self.w, self.h = landscape(A4) if land else A4
        self.y = self.h - 40

    def text(self, x, s, size=8, bold=False):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        self.c.drawString(x, self.y, s)

    def right(self, x, s, size=8):
        self.c.setFont("Helvetica", size)
        self.c.drawRightString(x, self.y, s)

    def nl(self, dy=12):
        self.y -= dy
        if self.y < 50:
            self.c.showPage()
            self.y = self.h - 40

    def save(self):
        self.c.save()


# --------------------------------------------------------------------------- #
def hdfc(path: Path):
    d = Doc(path)
    d.text(30, "HDFC BANK Ltd.", 14, True); d.nl(18)
    d.text(30, "MR RAHUL MEHTA"); d.text(520, "Account Branch : SHELA AHMEDABAD"); d.nl()
    d.text(30, "12 SAMPLE SOCIETY, AHMEDABAD 380015"); d.text(520, "Account No : 50100123456789"); d.nl()
    d.text(520, "IFSC : HDFC0001234"); d.nl()
    d.text(30, "Statement From : 01/04/2026 To : 30/04/2026"); d.nl(20)
    cols = [30, 80, 330, 430, 560, 660, 780]
    for x, h in zip(cols, ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]):
        d.text(x, h, bold=True)
    d.nl(16)
    for t, bal in running():
        parts = _wrap(t.desc, 42)
        ds = t.day.strftime("%d/%m/%y")
        d.text(cols[0], ds); d.text(cols[1], parts[0]); d.text(cols[2], t.ref); d.text(cols[3], ds)
        if t.debit: d.right(cols[4] + 70, western(t.debit))
        if t.credit: d.right(cols[5] + 70, western(t.credit))
        d.right(cols[6] + 70, western(bal)); d.nl()
        for p in parts[1:]:
            d.text(cols[1], p); d.nl()
    d.nl(10)
    d.text(30, "STATEMENT SUMMARY :-", bold=True); d.nl()
    d.text(30, "Opening Balance   Dr Count   Cr Count   Debits   Credits   Closing Bal"); d.nl()
    deb = sum((t.debit or 0) for t in TXNS); cre = sum((t.credit or 0) for t in TXNS)
    d.text(30, f"{western(OPENING)}   {sum(1 for t in TXNS if t.debit)}   {sum(1 for t in TXNS if t.credit)}   "
               f"{western(deb)}   {western(cre)}   {western(CLOSING)}"); d.nl()
    d.text(30, "This is a computer generated statement and does not require signature."); d.save()


def icici(path: Path):
    d = Doc(path)
    d.text(30, "ICICI Bank", 14, True); d.nl(18)
    d.text(30, "Statement of Transactions in Savings Account Number: 000401234567 for the period April 01, 2026 - April 30, 2026"); d.nl()
    d.text(30, "IFSC Code: ICIC0000104   Customer: RAHUL MEHTA"); d.nl(20)
    cols = [30, 60, 130, 200, 290, 560, 660, 760]
    for x, h in zip(cols, ["S No.", "Value Date", "Txn Date", "Cheque Number", "Transaction Remarks", "Withdrawal Amount (INR)", "Deposit Amount (INR)", "Balance (INR)"]):
        d.text(x, h, 7, True)
    d.nl(16)
    for i, (t, bal) in enumerate(running(), 1):
        ds = t.day.strftime("%d/%m/%Y")
        parts = _wrap(t.desc, 48)
        d.text(cols[0], str(i)); d.text(cols[1], ds); d.text(cols[2], ds); d.text(cols[3], t.ref[:10] or "-")
        d.text(cols[4], parts[0])
        d.right(cols[5] + 80, western(t.debit or D("0")))
        d.right(cols[6] + 80, western(t.credit or D("0")))
        d.right(cols[7] + 60, western(bal)); d.nl()
        for p in parts[1:]:
            d.text(cols[4], p); d.nl()
    d.save()


def sbi(path: Path):
    d = Doc(path)
    d.text(30, "State Bank of India", 14, True); d.nl(18)
    d.text(30, "Account Name : MR. RAHUL MEHTA"); d.nl()
    d.text(30, "Account Number : 00000039876543210"); d.nl()
    d.text(30, "IFS Code : SBIN0060123      Branch : SHELA"); d.nl()
    d.text(30, f"Balance as on 1 Apr 2026 : {inr(OPENING)}"); d.nl()
    d.text(30, "Account Statement from 1 Apr 2026 to 30 Apr 2026"); d.nl(20)
    cols = [30, 95, 160, 420, 560, 650, 760]
    for x, h in zip(cols, ["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"]):
        d.text(x, h, bold=True)
    d.nl(16)
    for t, bal in running():
        ds = f"{t.day.day} {t.day.strftime('%b %Y')}"
        desc = ("BY TRANSFER-" if t.credit else "TO TRANSFER-") + t.desc
        parts = _wrap(desc, 44)
        d.text(cols[0], ds); d.text(cols[1], ds); d.text(cols[2], parts[0]); d.text(cols[3], t.ref)
        if t.debit: d.right(cols[4] + 60, inr(t.debit))
        if t.credit: d.right(cols[5] + 60, inr(t.credit))
        d.right(cols[6] + 60, inr(bal)); d.nl()
        for p in parts[1:]:
            d.text(cols[2], p); d.nl()
    d.text(30, "**This is a computer generated statement and does not require a signature."); d.save()


def axis(path: Path):
    d = Doc(path)
    d.text(30, "AXIS BANK", 14, True); d.nl(18)
    d.text(30, "RAHUL MEHTA"); d.text(500, "Customer ID : 812345678"); d.nl()
    d.text(500, "IFSC Code : UTIB0001122"); d.nl()
    d.text(30, "Statement of Account No : 922010012345678 for the period (From : 01-04-2026 To : 30-04-2026)"); d.nl(20)
    cols = [30, 95, 160, 520, 610, 700, 790]
    for x, h in zip(cols, ["Tran Date", "Chq No", "Particulars", "Debit", "Credit", "Balance", "Init. Br"]):
        d.text(x, h, bold=True)
    d.nl(16)
    d.text(cols[0], "01-04-2026"); d.text(cols[2], "OPENING BALANCE"); d.right(cols[5] + 70, western(OPENING)); d.nl()
    for t, bal in running():
        parts = _wrap(t.desc, 60)
        d.text(cols[0], t.day.strftime("%d-%m-%Y")); d.text(cols[1], t.ref[:6]); d.text(cols[2], parts[0])
        if t.debit: d.right(cols[3] + 70, western(t.debit))
        if t.credit: d.right(cols[4] + 70, western(t.credit))
        d.right(cols[5] + 70, western(bal)); d.text(cols[6], "1122"); d.nl()
        for p in parts[1:]:
            d.text(cols[2], p); d.nl()
    d.text(cols[2], "TRANSACTION TOTAL"); d.nl()
    d.text(cols[2], f"CLOSING BALANCE"); d.right(cols[5] + 70, western(CLOSING)); d.nl()
    d.save()


def kotak(path: Path):
    d = Doc(path, land=False)
    d.text(30, "Kotak Mahindra Bank", 14, True); d.nl(18)
    d.text(30, "Account No. 4512345678   Currency INR   IFSC KKBK0002581"); d.nl()
    d.text(30, "Period 01-04-2026 to 30-04-2026"); d.nl()
    d.text(30, f"Opening Balance {western(OPENING)}(Cr)"); d.nl(20)
    cols = [30, 90, 330, 450, 540]
    for x, h in zip(cols, ["Date", "Narration", "Chq/Ref No", "Withdrawal (Dr)/ Deposit (Cr)", "Balance"]):
        d.text(x, h, 7, True)
    d.nl(16)
    for t, bal in running():
        parts = _wrap(t.desc, 40)
        d.text(cols[0], t.day.strftime("%d-%m-%Y")); d.text(cols[1], parts[0]); d.text(cols[2], t.ref[:12])
        amt = f"{western(t.debit)}(Dr)" if t.debit else f"{western(t.credit)}(Cr)"
        d.right(cols[3] + 80, amt); d.right(cols[4] + 50, f"{western(bal)}(Cr)"); d.nl()
        for p in parts[1:]:
            d.text(cols[1], p); d.nl()
    d.save()


LAYOUTS = {"HDFC": hdfc, "ICICI": icici, "SBI": sbi, "AXIS": axis, "KOTAK": kotak}


def build_all(outdir: Path) -> dict[str, Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for bank, fn in LAYOUTS.items():
        p = outdir / f"{bank.lower()}_sample.pdf"
        fn(p)
        paths[bank] = p
    return paths


if __name__ == "__main__":
    for bank, p in build_all(Path(__file__).resolve().parent.parent / "examples" / "samples").items():
        print(bank, p)
