"""Monitoramento da pasta de relatórios.

Ao iniciar, processa todos os arquivos existentes e depois acompanha a
pasta: arquivos novos ou alterados são lidos, gravados no banco e a
interface é avisada por um sinal Qt.
"""

import hashlib
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

from backup_monitor.config import load_config
from backup_monitor.database import initialize_db, save_records
from backup_monitor.notifier import send_backup_alert
from backup_monitor.parser import parse_file
from backup_monitor.status import ALERT_STATUSES

log = logging.getLogger(__name__)

# Pastas sincronizadas (OneDrive, Google Drive...) disparam eventos com o
# arquivo ainda sendo escrito: esperamos o tamanho/mtime estabilizarem.
STABLE_CHECK_INTERVAL_SEC = 0.6
STABLE_REQUIRED_CHECKS = 3
STABLE_MAX_WAIT_SEC = 30

# Arquivos temporários do Office e de sincronização
IGNORED_PREFIXES = ("~$", ".~", "~")

DEFAULT_EXTENSIONS = [".csv", ".xlsx", ".xls"]

FileKey = tuple[int, int]  # (mtime_ns, tamanho)


# --------------------------------------------------------------------------
# Utilitários de arquivo
# --------------------------------------------------------------------------

def is_report_file(path: str, extensions: list[str]) -> bool:
    name = os.path.basename(path)
    if name.startswith(IGNORED_PREFIXES):
        return False
    return os.path.splitext(name)[1].lower() in {e.lower() for e in extensions}


def file_key(path: str) -> FileKey | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def _is_readable(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            f.read(1)
    except OSError:
        return False
    return True


def wait_until_stable(path: str) -> bool:
    """Espera tamanho e mtime ficarem iguais por algumas checagens seguidas."""
    deadline = time.monotonic() + STABLE_MAX_WAIT_SEC
    last: FileKey | None = None
    same_count = 0

    while time.monotonic() < deadline:
        current = file_key(path) if _is_readable(path) else None
        if current is not None and current == last:
            same_count += 1
            if same_count >= STABLE_REQUIRED_CHECKS:
                return True
        else:
            same_count = 0
            last = current
        time.sleep(STABLE_CHECK_INTERVAL_SEC)

    log.warning("Arquivo não estabilizou a tempo: %s", path)
    return False


def list_report_files(directory: str, extensions: list[str], recursive: bool) -> list[str]:
    """Arquivos de relatório da pasta, do mais antigo para o mais recente."""
    try:
        if recursive:
            paths = [
                os.path.join(root, name)
                for root, _dirs, files in os.walk(directory)
                for name in files
            ]
        else:
            paths = [
                p for p in (os.path.join(directory, n) for n in os.listdir(directory))
                if os.path.isfile(p)
            ]
    except OSError as exc:
        log.error("Erro listando %s: %s", directory, exc)
        return []

    reports = [p for p in paths if is_report_file(p, extensions)]
    return sorted(reports, key=lambda p: (file_key(p) or (0, 0))[0])


def alert_fingerprint(records: list[dict]) -> str:
    """Identifica o conjunto de alertas, para não reenviar o mesmo e-mail."""
    alerts = sorted(
        f"{r.get('job_name') or ''}::{r.get('status') or ''}"
        for r in records
        if r.get("status") in ALERT_STATUSES
    )
    return hashlib.sha256("|".join(alerts).encode("utf-8", errors="ignore")).hexdigest()


# --------------------------------------------------------------------------
# Processamento
# --------------------------------------------------------------------------

@dataclass
class _FileState:
    processed_key: FileKey | None = None
    emailed_fingerprint: str | None = None


class ReportHandler(QObject, FileSystemEventHandler):
    """Recebe eventos do watchdog e processa os relatórios."""

    file_processed = pyqtSignal(str)

    def __init__(self, config: dict):
        QObject.__init__(self)
        FileSystemEventHandler.__init__(self)
        self.config = config
        self.extensions: list[str] = config.get("extensions") or DEFAULT_EXTENSIONS
        self._state: dict[str, _FileState] = {}

    # Eventos do watchdog -------------------------------------------------
    def on_created(self, event: FileSystemEvent) -> None:
        self._handle(event.src_path, event.is_directory)

    def on_modified(self, event: FileSystemEvent) -> None:
        self._handle(event.src_path, event.is_directory)

    def on_moved(self, event: FileSystemEvent) -> None:
        # Sincronizadores costumam gravar um temporário e depois renomear
        self._handle(getattr(event, "dest_path", ""), event.is_directory)

    def _handle(self, path: str, is_directory: bool) -> None:
        if path and not is_directory and is_report_file(path, self.extensions):
            self.process(path, notify=True)

    # ---------------------------------------------------------------------
    def process(self, file_path: str, notify: bool) -> None:
        file_path = os.path.abspath(file_path)
        if not wait_until_stable(file_path):
            return

        key = file_key(file_path)
        state = self._state.setdefault(file_path, _FileState())
        if key is None or state.processed_key == key:
            return  # sumiu ou não mudou desde a última leitura

        log.info("Processando %s", file_path)
        records = parse_file(file_path, self.config)
        if not records:
            log.info("Nada extraído de %s", file_path)
            return

        try:
            changed = save_records(records)
        except Exception as exc:
            log.error("Erro salvando %s no banco: %s", file_path, exc)
            return
        if changed:
            log.info("%d registros inseridos/atualizados.", changed)

        state.processed_key = key

        fingerprint = alert_fingerprint(records)
        if (
            notify
            and state.emailed_fingerprint != fingerprint
            and send_backup_alert(records, os.path.basename(file_path))
        ):
            state.emailed_fingerprint = fingerprint

        self.file_processed.emit(file_path)


class _MonitorWorker(QObject):
    """Roda em um QThread: varredura inicial + observer do watchdog."""

    def __init__(self, handler: ReportHandler, directory: str, recursive: bool):
        super().__init__()
        self.handler = handler
        self.directory = directory
        self.recursive = recursive
        self._stopping = False
        # Polling é mais confiável que eventos nativos em pastas sincronizadas
        self.observer = PollingObserver(timeout=1.0)

    def stop(self) -> None:
        self._stopping = True
        self.observer.stop()

    def run(self) -> None:
        if not os.path.isdir(self.directory):
            log.warning("Pasta não existe: %s", self.directory)
            return

        self._initial_scan()
        if self._stopping:
            return

        self.observer.schedule(self.handler, self.directory, recursive=self.recursive)
        self.observer.start()
        log.info("Observando %s", self.directory)

        try:
            while not self._stopping:
                time.sleep(0.5)
        finally:
            self.observer.stop()
            self.observer.join()

    def _initial_scan(self) -> None:
        """Processa os arquivos existentes; e-mail só para o mais recente."""
        files = list_report_files(self.directory, self.handler.extensions, self.recursive)
        latest = files[-1] if files else None
        for path in files:
            if self._stopping:
                return
            try:
                self.handler.process(path, notify=(path == latest))
            except Exception:
                log.exception("Erro processando %s", path)


class FolderMonitor:
    """Fachada usada pela interface: ``start``, ``stop`` e ``restart``."""

    def __init__(self, on_file_processed: Callable[[str], None] | None = None):
        self.on_file_processed = on_file_processed
        self._thread: QThread | None = None
        self._worker: _MonitorWorker | None = None
        self._handler: ReportHandler | None = None

    def start(self, directory: str, config: dict | None = None) -> bool:
        if not directory or not os.path.isdir(directory):
            return False

        initialize_db()
        cfg = config or load_config()

        self._handler = ReportHandler(cfg)
        if self.on_file_processed:
            self._handler.file_processed.connect(self.on_file_processed)

        self._worker = _MonitorWorker(self._handler, directory, bool(cfg.get("recursive")))
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._thread.start()
        return True

    def stop(self, wait_ms: int = 3000) -> None:
        if self._worker is not None:
            self._worker.stop()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(wait_ms)
        self._worker = self._thread = self._handler = None

    def restart(self, directory: str, config: dict | None = None) -> bool:
        self.stop()
        return self.start(directory, config)
