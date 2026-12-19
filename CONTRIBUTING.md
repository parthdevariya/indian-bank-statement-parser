# Contributing

Thanks for helping make Indian bank statements easier to work with.

## Never share real statements

Bank statements contain account numbers, balances and the names of everyone you transact with. **Do not attach real statements to issues or pull requests**, not even "redacted" PDFs (text can survive under black boxes).

Instead:

1. Run `python -c "import pdfplumber; print(pdfplumber.open('yours.pdf').pages[0].extract_text())"`.
2. Copy only the header line and two or three rows.
3. Replace every name, number and amount with made-up values, keeping the *format* (spacing, date style, Cr/Dr markers) the same.
4. Paste that into the issue.

## Adding a bank layout

1. Add a function to `tests/samples.py` that draws a fictional statement in that bank's layout, and register it in `LAYOUTS`.
2. Add the bank code to the `parametrize` lists in `tests/test_pdf_layouts.py`.
3. Run `pytest`. If the layout fails, fix the parser in a general way (new date style, marker, footer phrase) rather than adding a bank-specific branch.
4. If the bank is new, add it to `BANKS` in `src/indian_bank_parser/banks.py` with its IFSC prefix.

## Development

```bash
pip install -e ".[dev]"
pytest
python tests/samples.py   # regenerate examples/samples/*.pdf
```
