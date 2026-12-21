# Indian Bank Statement Parser

**Turn HDFC, ICICI, SBI, Axis and Kotak statement PDFs into clean, balance-checked transactions with one line of Python.**

[![tests](https://github.com/parthdevariya/indian-bank-statement-parser/actions/workflows/tests.yml/badge.svg)](https://github.com/parthdevariya/indian-bank-statement-parser/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![offline](https://img.shields.io/badge/runs-100%25%20offline-success)

```python
from indian_bank_parser import parse_pdf

st = parse_pdf("hdfc_april.pdf", password="optional")
print(st.bank, len(st.transactions), st.reconciles)   # HDFC 12 True
st.to_dataframe()                                      # or .to_csv() / .to_json()
```

Every accountant, fintech and bookkeeping tool in India has to read bank statements, and every bank lays out its PDF differently. Most parsers hard-code column positions, so they break as soon as a bank moves a column. This library takes a different approach, so you can trust the numbers it gives you.

## Why this one

- **Works without knowing the layout.** Every Indian statement row has the same shape once you read it as text: a date, a narration, one or two amounts, and a running balance. The parser reads that shape rather than pixel positions.
- **Uses the running balance to decide debit or credit.** It doesn't guess from the column. If a row moved the balance down by ₹486, it's a debit. It also catches PDFs where text extraction jumbled the columns.
- **Checks itself.** Every statement is reconciled (`opening + credits − debits = closing`), and any row that doesn't match the running balance is reported in `st.warnings`. You know when to look twice.
- **Built for Indian formats.** It handles lakh/crore grouping (`1,25,000.00`), `Cr`/`Dr`/`(Dr)` markers, overdraft balances, `dd/mm/yy`, `1 Apr 2026` and `01-Apr-26` dates, wrapped narrations, `B/F` rows, newest-first exports and password-protected PDFs.
- **Tags each transaction's channel:** UPI, NEFT, RTGS, IMPS, ATM, CARD, NACH, CHEQUE, CASH, INTEREST, CHARGES, SALARY or TRANSFER.
- **Private by design.** It runs entirely on your machine: no API, no upload, no telemetry. Account numbers are masked to the last 4 digits by default.

## Install

```bash
pip install git+https://github.com/parthdevariya/indian-bank-statement-parser
# with pandas support
pip install "indian-bank-statement-parser[pandas] @ git+https://github.com/parthdevariya/indian-bank-statement-parser"
```

## Command line

```bash
bank-parse statement.pdf                      # CSV to stdout
bank-parse statement.pdf -f json -o out.json  # JSON file
bank-parse statement.pdf -f summary           # quick check
bank-parse statement.pdf -p MYPASSWORD        # protected PDFs
```

```text
$ bank-parse examples/samples/hdfc_sample.pdf -f summary
Bank          HDFC
Account       XXXXXXXXXX6789
Period        2026-04-01 to 2026-04-30
Transactions  12
Opening       48250.75
Credits       366062.00
Debits        61959.20
Closing       352353.55
Reconciles    yes
```

## What you get

Each `Transaction` has `date`, `value_date`, `description`, `debit`, `credit`, `amount` (signed), `balance`, `channel` and `inferred`. The `inferred` flag is true only when debit/credit had to come from keywords because there was no balance to check against. Amounts are `Decimal`, never floats, because this is money.

The `Statement` carries `bank`, `ifsc`, `account_number` (masked), `period_from`/`period_to`, `opening_balance`/`closing_balance`, `total_debits`/`total_credits`, `reconciles` and `warnings`.

See [`examples/sbi_sample.json`](examples/sbi_sample.json) for full output.

## Supported banks

| Bank | Detected | Layout covered by tests |
|---|:-:|:-:|
| HDFC Bank | ✅ | ✅ |
| ICICI Bank | ✅ | ✅ |
| State Bank of India | ✅ | ✅ |
| Axis Bank | ✅ | ✅ |
| Kotak Mahindra Bank | ✅ | ✅ |
| Yes, IDFC FIRST, IndusInd, PNB, Bank of Baroda, Canara, Union Bank | ✅ | generic parser |

Banks are detected from the IFSC code first, then from the letterhead. The generic parser handles most other banks' text PDFs. If yours doesn't parse cleanly, please [open an issue](https://github.com/parthdevariya/indian-bank-statement-parser/issues) with an **anonymised** snippet of the text.

The test suite builds fictional PDFs that follow each bank's real column order, date format and Dr/Cr conventions (see [`tests/samples.py`](tests/samples.py)), then checks every row and the reconciliation. All names and numbers in the samples are made up.

## Not yet supported

- **Scanned statements** (images with no text layer). Run OCR first, for example `ocrmypdf in.pdf out.pdf`, then parse the output.
- **Credit card statements.** They use a different structure. Planned.
- **Excel/CSV downloads.** Usually easy to read directly. A helper is planned.

## Use cases

Loan underwriting and income checks · GST and bookkeeping automation · importing into Tally, Zoho Books or Business Central · personal-finance apps · expense analytics · audit sampling.

## Contributing

Contributions are welcome, especially layouts for more banks. See [CONTRIBUTING.md](CONTRIBUTING.md). **Never commit a real statement.** Add a fictional layout to `tests/samples.py` instead.

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT © [Parth Devariya](https://parthdevariya.com)
