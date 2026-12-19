from decimal import Decimal

import pytest

from indian_bank_parser import parse_pdf

from .samples import CLOSING, OPENING, TXNS, build_all


@pytest.fixture(scope="session")
def pdfs(tmp_path_factory):
    return build_all(tmp_path_factory.mktemp("samples"))


@pytest.mark.parametrize("bank", ["HDFC", "ICICI", "SBI", "AXIS", "KOTAK"])
def test_layout_parses_and_reconciles(pdfs, bank):
    st = parse_pdf(pdfs[bank])

    assert st.bank == bank
    assert st.opening_balance == OPENING
    assert st.closing_balance == CLOSING
    assert st.reconciles is True
    assert st.warnings == []
    assert len(st.transactions) == len(TXNS)

    for got, want in zip(st.transactions, TXNS):
        assert got.date == want.day
        assert got.debit == want.debit
        assert got.credit == want.credit
        assert not got.inferred


@pytest.mark.parametrize("bank", ["HDFC", "ICICI", "SBI", "AXIS", "KOTAK"])
def test_account_number_masked(pdfs, bank):
    st = parse_pdf(pdfs[bank])
    assert st.account_number is not None
    assert st.account_number[:-4].strip("X") == ""


def test_unmasked_on_request(pdfs):
    st = parse_pdf(pdfs["HDFC"], mask_account=False)
    assert st.account_number == "50100123456789"


def test_channels(pdfs):
    st = parse_pdf(pdfs["HDFC"])
    assert [t.channel for t in st.transactions] == [
        "UPI", "NEFT", "ATM", "CARD", "IMPS", "UPI", "NACH", "CHEQUE", "UPI", "RTGS",
        "CHARGES", "INTEREST",
    ]


def test_narration_dates_stay_in_description(pdfs):
    last = parse_pdf(pdfs["AXIS"]).transactions[-1]
    assert "01-04-2026 TO 30-04-2026" in last.description
    assert last.value_date is None


def test_totals(pdfs):
    st = parse_pdf(pdfs["ICICI"])
    assert st.total_debits == sum((t.debit or Decimal(0)) for t in TXNS)
    assert st.total_credits == sum((t.credit or Decimal(0)) for t in TXNS)


def test_password_protected(tmp_path):
    from reportlab.lib import pdfencrypt
    from reportlab.pdfgen import canvas

    from indian_bank_parser import ParseError

    p = tmp_path / "locked.pdf"
    c = canvas.Canvas(str(p), encrypt=pdfencrypt.StandardEncryption("secret", canPrint=1))
    c.drawString(50, 800, "HDFC BANK  IFSC HDFC0001234")
    c.drawString(50, 780, "01/04/26 UPI/DR/12345/SHOP 100.00 900.00")
    c.save()

    with pytest.raises(ParseError, match="password"):
        parse_pdf(p)
    st = parse_pdf(p, password="secret")
    assert st.bank == "HDFC"
    assert len(st.transactions) == 1


def test_scanned_pdf_gives_clear_error(tmp_path):
    from reportlab.pdfgen import canvas

    from indian_bank_parser import ParseError

    p = tmp_path / "blank.pdf"
    canvas.Canvas(str(p)).save()
    with pytest.raises(ParseError, match="scanned"):
        parse_pdf(p)
