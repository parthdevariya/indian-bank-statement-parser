from datetime import date
from decimal import Decimal as D

import pytest

from indian_bank_parser import classify_channel, detect_bank, parse_text
from indian_bank_parser.tokens import parse_date, split_tail_amounts


@pytest.mark.parametrize("s,expected", [
    ("01/04/2026", date(2026, 4, 1)),
    ("01/04/26", date(2026, 4, 1)),
    ("1-4-2026", date(2026, 4, 1)),
    ("01.04.2026", date(2026, 4, 1)),
    ("01-Apr-2026", date(2026, 4, 1)),
    ("1 Apr 2026", date(2026, 4, 1)),
    ("01 April, 2026", date(2026, 4, 1)),
    ("15-Sep-26", date(2026, 9, 15)),
    ("15 Sept 2026", date(2026, 9, 15)),
    ("31/02/2026", None),
    ("hello", None),
])
def test_parse_date(s, expected):
    assert parse_date(s) == expected


def test_tail_amounts_indian_grouping():
    rest, amts = split_tail_amounts("NEFT CR-ACME 1,25,000.00 3,52,353.55")
    assert rest == "NEFT CR-ACME"
    assert amts == [(D("125000.00"), None), (D("352353.55"), None)]


def test_tail_amounts_with_markers_and_dash():
    _, amts = split_tail_amounts("UPI/SHOP 486.00(Dr) 47,764.75(Cr)")
    assert amts == [(D("486.00"), "DR"), (D("47764.75"), "CR")]
    _, amts = split_tail_amounts("ATM WDL 10,000.00 - 1,62,764.75")
    assert amts == [(D("10000.00"), None), (None, None), (D("162764.75"), None)]


def test_reference_numbers_are_not_amounts():
    rest, amts = split_tail_amounts("UPI/DR/609112345678")
    assert amts == []


@pytest.mark.parametrize("text,bank", [
    ("Statement ... IFSC: SBIN0001234 ... transfer to HDFC BANK", "SBI"),
    ("AXIS BANK LTD\nCustomer ID", "AXIS"),
    ("Kotak Mahindra Bank", "KOTAK"),
    ("some random text", "UNKNOWN"),
])
def test_detect_bank(text, bank):
    assert detect_bank(text) == bank


@pytest.mark.parametrize("desc,channel", [
    ("UPI/DR/1234/SHOP/YESB/shop@ybl", "UPI"),
    ("NEFT CR-ICIC0000104-ACME", "NEFT"),
    ("IMPS/P2A/1234/RAVI", "IMPS"),
    ("NWD-416021XXXXXX1234-ATM", "ATM"),
    ("POS 416021XXXXXX1234 STORE", "CARD"),
    ("ACH D- TP ACH ICICI PRU", "NACH"),
    ("SALARY FOR APR 2026", "SALARY"),
    ("Something else", "OTHER"),
])
def test_channels(desc, channel):
    assert classify_channel(desc) == channel


def test_direction_from_balance_without_markers():
    st = parse_text("""
        Opening Balance : 1,000.00
        01/04/2026 SHOP 200.00 800.00
        02/04/2026 REFUND FROM SHOP 50.00 850.00
        03/04/2026 SOMETHING 850.00 1,700.00
    """)
    assert [(t.debit, t.credit) for t in st.transactions] == [
        (D("200.00"), None), (None, D("50.00")), (None, D("850.00"))]
    assert st.reconciles is True


def test_wrapped_narration_and_amounts_on_next_line():
    st = parse_text("""
        Opening Balance 500.00
        01/04/2026 NEFT CR-ACME EXPORTS
        PVT LTD INVOICE 42
        1,000.00 1,500.00
    """)
    t = st.transactions[0]
    assert t.description == "NEFT CR-ACME EXPORTS PVT LTD INVOICE 42"
    assert t.credit == D("1000.00")


def test_reverse_chronological_is_reordered():
    st = parse_text("""
        03/04/2026 C 100.00 1,100.00
        02/04/2026 B 300.00 1,000.00
        01/04/2026 A 200.00 1,300.00
        Opening Balance 1,500.00
    """)
    assert [t.description for t in st.transactions] == ["A", "B", "C"]
    assert any("reverse" in w for w in st.warnings)
    assert [(t.debit, t.credit) for t in st.transactions] == [
        (D("200.00"), None), (D("300.00"), None), (None, D("100.00"))]


def test_overdraft_balance_with_dr_marker():
    st = parse_text("""
        Opening Balance 100.00 Cr
        01/04/2026 CHQ PAID 500.00 400.00 Dr
    """)
    t = st.transactions[0]
    assert t.balance == D("-400.00")
    assert t.debit == D("500.00")
    assert st.reconciles is True


def test_mismatch_is_reported():
    st = parse_text("""
        Opening Balance 1,000.00
        01/04/2026 SHOP 200.00 700.00
    """)
    assert any("running balance" in w for w in st.warnings)


def test_exports():
    st = parse_text("""
        Opening Balance 1,000.00
        01/04/2026 UPI/SHOP 200.00 800.00
    """)
    csv_text = st.to_csv()
    assert csv_text.splitlines()[0].startswith("date,value_date,description,channel")
    assert "2026-04-01" in csv_text
    data = st.to_dict()
    assert data["transactions"][0]["amount"] == "-200.00"
    assert data["reconciles"] is True
