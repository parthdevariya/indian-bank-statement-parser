import json

from indian_bank_parser.cli import main

from .samples import build_all


def test_cli_csv_json_summary(tmp_path, capsys):
    pdf = build_all(tmp_path)["KOTAK"]

    out = tmp_path / "out.csv"
    assert main([str(pdf), "-o", str(out)]) == 0
    assert out.read_text().count("\n") == 13  # header + 12 rows

    assert main([str(pdf), "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["bank"] == "KOTAK" and data["reconciles"] is True

    assert main([str(pdf), "-f", "summary"]) == 0
    assert "Reconciles    yes" in capsys.readouterr().out


def test_cli_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.pdf")]) == 2
    assert "error" in capsys.readouterr().err
