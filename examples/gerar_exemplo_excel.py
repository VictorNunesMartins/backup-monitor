"""Gera ``relatorio_excel.xlsx``: três dias de execuções para testar o monitor.

Uso::

    python examples/gerar_exemplo_excel.py
"""

import os
from datetime import date, timedelta

import pandas as pd

OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "relatorio_excel.xlsx")

JOBS = [
    ("Backup Job SRV-ARQUIVOS", "Success"),
    ("Backup Job SRV-BANCO", "Failed"),
    ("Backup Job SRV-EMAIL", "Warning"),
    ("Backup Job SRV-AD", "Success"),
    ("Replication SRV-ERP", "Completed with warnings"),
]


def main() -> None:
    today = date.today()
    rows = [
        {
            "Job Name": name,
            "Last Result": result,
            "Creation Time": (today - timedelta(days=offset)).strftime("%d/%m/%Y"),
        }
        for offset in range(3)
        for name, result in JOBS
    ]

    df = pd.DataFrame(rows)
    df.to_excel(OUTPUT, index=False, sheet_name="Relatório")
    print(f"Gerado: {OUTPUT} ({len(df)} linhas)")


if __name__ == "__main__":
    main()
