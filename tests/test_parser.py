from pathlib import Path

import pandas as pd

from backup_monitor.parser import detect_columns, parse_date, parse_file
from backup_monitor.status import FAILED, SUCCESS, WARNING

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
CONFIG = {"column_map": {}, "status_overrides": {}}


def statuses(records):
    return {r["job_name"]: r["status"] for r in records}


def test_parse_english_csv():
    records = parse_file(str(EXAMPLES / "relatorio_ingles.csv"), CONFIG)
    assert len(records) == 5
    assert statuses(records)["VMW - SRV-BANCO"] == FAILED
    assert {r["report_date"] for r in records} == {"2026-07-12"}


def test_parse_portuguese_csv_with_semicolons():
    records = parse_file(str(EXAMPLES / "relatorio_portugues.csv"), CONFIG)
    result = statuses(records)
    assert result["SRV-ARQUIVOS"] == SUCCESS
    assert result["SRV-EMAIL"] == WARNING
    assert result["SRV-ERP"] == WARNING
    assert {r["report_date"] for r in records} == {"2026-07-12"}


def test_parse_excel():
    records = parse_file(str(EXAMPLES / "relatorio_excel.xlsx"), CONFIG)
    assert len(records) == 15
    assert len({r["report_date"] for r in records}) == 3


def test_headerless_csv_uses_filename_date(tmp_path):
    report = tmp_path / "backup_2026-01-31.csv"
    report.write_text("SRV-A;Sucesso\nSRV-B;Falha\n", encoding="utf-8")

    records = parse_file(str(report), CONFIG)

    assert statuses(records) == {"SRV-A": SUCCESS, "SRV-B": FAILED}
    assert {r["report_date"] for r in records} == {"2026-01-31"}


def test_manual_column_map_wins():
    df = pd.DataFrame({"Alvo": ["a"], "Servidor": ["b"], "Resultado": ["ok"]})
    cols = detect_columns(df, {"name": "Alvo"})
    assert cols["name"] == "Alvo"
    assert cols["status"] == "Resultado"


def test_parse_date_formats():
    assert parse_date("2026-07-12") == pd.Timestamp(2026, 7, 12)
    assert parse_date("12/07/2026") == pd.Timestamp(2026, 7, 12)
    assert parse_date("42") is None
    assert parse_date("nan") is None
