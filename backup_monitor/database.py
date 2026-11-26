"""Histórico de execuções em SQLite.

Cada par (job, data) é único: se um relatório for reprocessado ou
corrigido, o registro existente é atualizado em vez de duplicado.
"""

import logging
import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager

import pandas as pd

from backup_monitor.config import DB_PATH

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS backups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_name    TEXT NOT NULL,
    status      TEXT NOT NULL,
    raw_status  TEXT,
    report_date TEXT NOT NULL,
    source_file TEXT,
    UNIQUE (job_name, report_date)
)
"""

_UPSERT = """
INSERT INTO backups (job_name, status, raw_status, report_date, source_file)
VALUES (:job_name, :status, :raw_status, :report_date, :source_file)
ON CONFLICT (job_name, report_date) DO UPDATE SET
    status      = excluded.status,
    raw_status  = excluded.raw_status,
    source_file = excluded.source_file
WHERE status != excluded.status
   OR source_file != excluded.source_file
"""


@contextmanager
def _connect(db_path: str) -> Iterator[sqlite3.Connection]:
    """Conexão que faz commit ao final e sempre é fechada."""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        yield conn


def initialize_db(db_path: str = DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.execute(_SCHEMA)


def save_records(records: Iterable[dict], db_path: str = DB_PATH) -> int:
    """Insere ou atualiza registros. Retorna quantas linhas mudaram."""
    affected = 0
    with _connect(db_path) as conn:
        for record in records:
            params = {
                "job_name": record["job_name"],
                "status": record["status"],
                "raw_status": record.get("raw_status", ""),
                "report_date": record["report_date"],
                "source_file": record.get("source_file", ""),
            }
            try:
                affected += max(conn.execute(_UPSERT, params).rowcount, 0)
            except sqlite3.Error as exc:
                log.error("Erro ao gravar %s: %s", params["job_name"], exc)
    return affected


def load_history(db_path: str = DB_PATH, watch_directory: str | None = None) -> pd.DataFrame:
    """Carrega o histórico como DataFrame.

    Com ``watch_directory``, devolve só registros de arquivos daquela pasta:
    o dashboard acompanha a pasta escolhida sem apagar o histórico das demais.
    """
    with _connect(db_path) as conn:
        df = pd.read_sql_query("SELECT * FROM backups", conn)

    if df.empty:
        return df

    df["report_date"] = pd.to_datetime(df["report_date"], errors="coerce")
    df = df.dropna(subset=["report_date"])

    if watch_directory:
        prefix = os.path.normcase(os.path.normpath(watch_directory)) + os.sep
        sources = df["source_file"].fillna("").map(
            lambda p: os.path.normcase(os.path.normpath(p)) if p else ""
        )
        df = df[sources.str.startswith(prefix)]

    return df.copy()
