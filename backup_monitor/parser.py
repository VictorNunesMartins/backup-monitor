"""Leitura genérica de relatórios de backup (CSV ou Excel).

Aceita qualquer relatório tabular que tenha, em alguma coluna:

* um **nome** de job/servidor/tarefa;
* um **status** (Success/Failed/Warning, em português ou inglês);
* uma **data** — opcional: sem ela, usa a data do nome do arquivo ou a
  data de modificação.

As colunas são detectadas pelo cabeçalho e pelo conteúdo, mas podem ser
fixadas no ``config.json`` (chave ``column_map``).

Teste rápido, sem abrir a interface::

    python -m backup_monitor.parser examples/exemplo_relatorio.csv
"""

import logging
import os
import re
import warnings
from datetime import datetime
from typing import TypedDict

import pandas as pd

from backup_monitor.config import load_config
from backup_monitor.status import OTHER, looks_like_status, normalize_status, normalize_text

log = logging.getLogger(__name__)

CSV_EXTENSIONS = (".csv", ".txt")
EXCEL_EXTENSIONS = (".xlsx", ".xlsm", ".xls")
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1")

# Nomes de cabeçalho reconhecidos (já normalizados com normalize_text).
HEADER_HINTS: dict[str, set[str]] = {
    "date": {
        "data", "date", "dia", "reportdate", "datadorelatorio", "datetime",
        "timestamp", "time", "dataexecucao", "executiontime", "creationtime",
        "starttime", "endtime", "lastrun", "ultimaexecucao", "horario",
    },
    "status": {
        "status", "estado", "resultado", "result", "situacao", "lastresult",
        "jobstatus", "sessionstatus", "backupstatus",
    },
    "name": {
        "job", "jobname", "nome", "name", "tarefa", "task", "backupjob",
        "servidor", "server", "host", "hostname", "cliente", "client", "vm",
        "maquina", "machine", "descricao", "description", "objeto", "object",
        "device", "dispositivo", "agente", "agent",
    },
}

# Frações mínimas de valores válidos para uma coluna ser reconhecida pelo conteúdo
MIN_STATUS_RATIO = 0.5
MIN_DATE_RATIO = 0.6

DATE_IN_FILENAME_RE = re.compile(
    r"(\d{4})[-_.](\d{2})[-_.](\d{2})|(\d{2})[-_.](\d{2})[-_.](\d{4})"
)
ISO_DATE_RE = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")
PLAIN_NUMBER_RE = re.compile(r"\d{1,6}([.,]\d+)?")
EMPTY_MARKERS = {"", "nan", "none", "nat"}


class BackupRecord(TypedDict):
    job_name: str
    status: str
    raw_status: str
    report_date: str  # YYYY-MM-DD
    source_file: str


ColumnMap = dict[str, str | None]


# --------------------------------------------------------------------------
# Leitura de arquivos
# --------------------------------------------------------------------------

def _read_csv(file_path: str) -> list[pd.DataFrame]:
    last_error: Exception | None = None
    for encoding in CSV_ENCODINGS:
        try:
            df = pd.read_csv(
                file_path,
                sep=None,  # detecta o delimitador (',', ';', tab...)
                engine="python",
                encoding=encoding,
                dtype=str,
                skip_blank_lines=True,
            )
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError:
            return []
        return [df] if not df.empty else []

    log.warning("Não foi possível decodificar %s: %s", file_path, last_error)
    return []


def _read_excel(file_path: str) -> list[pd.DataFrame]:
    try:
        sheets = pd.read_excel(file_path, sheet_name=None, dtype=str)
    except Exception as exc:  # openpyxl/xlrd levantam vários tipos
        log.warning("Erro lendo Excel %s: %s", file_path, exc)
        return []
    return [df for df in sheets.values() if not df.empty]


def read_tables(file_path: str) -> list[pd.DataFrame]:
    """Lê o arquivo e devolve uma tabela por aba (CSV tem uma só)."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in CSV_EXTENSIONS:
        return _read_csv(file_path)
    if ext in EXCEL_EXTENSIONS:
        return _read_excel(file_path)
    return []


def _fix_headerless(df: pd.DataFrame) -> pd.DataFrame:
    """Recupera a primeira linha de relatórios sem cabeçalho.

    Sem cabeçalho, o pandas transforma a primeira linha de dados em nomes
    de coluna. Se esses "nomes" parecem dados (datas ou status), a linha
    volta para o corpo da tabela e as colunas recebem nomes genéricos.
    """
    header_is_data = any(
        looks_like_status(col) or parse_date(col) is not None for col in df.columns
    )
    if not header_is_data:
        return df

    generic = [f"col_{i}" for i in range(len(df.columns))]
    header_row = pd.DataFrame([[str(c) for c in df.columns]], columns=generic)
    return pd.concat([header_row, df.set_axis(generic, axis=1)], ignore_index=True)


# --------------------------------------------------------------------------
# Datas
# --------------------------------------------------------------------------

def parse_date(value: object) -> pd.Timestamp | None:
    """Interpreta um valor como data (ISO ou formato brasileiro)."""
    text = str(value).strip()
    if normalize_text(text) in EMPTY_MARKERS:
        return None
    if PLAIN_NUMBER_RE.fullmatch(text):  # "42" não é uma data útil
        return None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if ISO_DATE_RE.match(text):
            parsed = pd.to_datetime(text, errors="coerce", yearfirst=True)
        else:
            parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    return None if pd.isna(parsed) else parsed


def _date_from_filename(file_path: str) -> datetime | None:
    match = DATE_IN_FILENAME_RE.search(os.path.basename(file_path))
    if not match:
        return None
    try:
        if match.group(1):  # AAAA-MM-DD
            year, month, day = match.group(1, 2, 3)
        else:  # DD-MM-AAAA
            day, month, year = match.group(4, 5, 6)
        return datetime(int(year), int(month), int(day))
    except ValueError:
        return None


def _fallback_date(file_path: str) -> datetime:
    """Data do nome do arquivo ou, em último caso, a data de modificação."""
    from_name = _date_from_filename(file_path)
    if from_name is not None:
        return from_name
    try:
        return datetime.fromtimestamp(os.path.getmtime(file_path))
    except OSError:
        return datetime.now()


# --------------------------------------------------------------------------
# Detecção de colunas
# --------------------------------------------------------------------------

def _column_scores(series: pd.Series) -> tuple[float, float]:
    """Fração de valores que parecem (data, status)."""
    sample = series.dropna().astype(str).str.strip()
    sample = sample[sample != ""].head(200)
    if sample.empty:
        return 0.0, 0.0

    date_hits = sum(parse_date(v) is not None for v in sample)
    status_hits = sum(looks_like_status(v) for v in sample)
    return date_hits / len(sample), status_hits / len(sample)


def detect_columns(df: pd.DataFrame, column_map: ColumnMap | None = None) -> ColumnMap:
    """Decide quais colunas guardam nome, status e data.

    Prioridade: mapeamento manual > nome do cabeçalho > conteúdo.
    """
    result: ColumnMap = {"name": None, "status": None, "date": None}
    columns = list(df.columns)

    def free(cols):
        return [c for c in cols if c not in result.values()]

    # 1) Mapeamento manual do config.json
    for role, wanted in (column_map or {}).items():
        if role in result and wanted in columns:
            result[role] = wanted

    # 2) Nome do cabeçalho
    for role in ("date", "status", "name"):
        if result[role] is None:
            result[role] = next(
                (c for c in free(columns) if normalize_text(c) in HEADER_HINTS[role]),
                None,
            )

    # 3) Conteúdo das colunas
    scores = {col: _column_scores(df[col]) for col in columns}

    if result["status"] is None:
        best = max(free(columns), key=lambda c: scores[c][1], default=None)
        if best is not None and scores[best][1] >= MIN_STATUS_RATIO:
            result["status"] = best

    if result["date"] is None:
        best = max(free(columns), key=lambda c: scores[c][0], default=None)
        if best is not None and scores[best][0] >= MIN_DATE_RATIO:
            result["date"] = best

    if result["name"] is None:
        # Coluna de texto restante com mais valores distintos
        text_columns = [
            c for c in free(columns) if scores[c][0] < 0.5 and scores[c][1] < 0.5
        ]
        if text_columns:
            result["name"] = max(text_columns, key=lambda c: df[c].astype(str).nunique())
        else:
            result["name"] = next(iter(free(columns)), None)

    return result


# --------------------------------------------------------------------------
# Parse principal
# --------------------------------------------------------------------------

def _clean(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if normalize_text(text) in EMPTY_MARKERS else text


def parse_file(file_path: str, config: dict | None = None) -> list[BackupRecord]:
    """Lê um relatório CSV/Excel e devolve um registro por linha."""
    cfg = config or load_config()
    overrides = {
        str(k).strip().lower(): v for k, v in (cfg.get("status_overrides") or {}).items()
    }

    tables = read_tables(file_path)
    if not tables:
        return []

    source_file = os.path.normpath(os.path.abspath(file_path))
    fallback_date = _fallback_date(file_path).strftime("%Y-%m-%d")
    records: list[BackupRecord] = []

    for df in tables:
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue

        df = _fix_headerless(df)
        cols = detect_columns(df, cfg.get("column_map"))
        if cols["name"] is None and cols["status"] is None:
            log.info("Nenhuma coluna reconhecida em %s; aba ignorada.", file_path)
            continue

        for idx, row in df.iterrows():
            job_name = _clean(row[cols["name"]]) if cols["name"] else ""
            raw_status = _clean(row[cols["status"]]) if cols["status"] else ""

            report_date = fallback_date
            if cols["date"]:
                parsed = parse_date(row[cols["date"]])
                if parsed is not None:
                    report_date = parsed.strftime("%Y-%m-%d")

            records.append(
                BackupRecord(
                    job_name=job_name or f"Linha {idx + 1}",
                    status=normalize_status(raw_status, overrides) if raw_status else OTHER,
                    raw_status=raw_status,
                    report_date=report_date,
                    source_file=source_file,
                )
            )

    return records


def _cli() -> None:
    import sys

    if len(sys.argv) < 2:
        print("Uso: python -m backup_monitor.parser <arquivo.csv|xlsx>")
        raise SystemExit(1)

    path = sys.argv[1]
    rows = parse_file(path)
    print(f"{len(rows)} registros extraídos de {path}:")
    for r in rows[:20]:
        print(f"  {r['report_date']}  {r['status']:8}  {r['job_name']}")


if __name__ == "__main__":
    _cli()
