"""Configuração persistente do Backup Monitor.

Tudo fica numa pasta do usuário, fora do repositório:

* Windows: ``%APPDATA%\\BackupMonitor``
* Linux/macOS: ``~/.config/BackupMonitor``

Arquivos:

* ``config.json`` — pasta monitorada, extensões, mapeamento de colunas etc.
* ``backup_monitor.db`` — banco SQLite com o histórico processado.
"""

import copy
import json
import logging
import os

log = logging.getLogger(__name__)

APP_DIR_NAME = "BackupMonitor"


def get_app_dir() -> str:
    """Pasta de dados do app (criada se não existir)."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.path.join(os.path.expanduser("~"), ".config")

    path = os.path.join(base, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


CONFIG_PATH = os.path.join(get_app_dir(), "config.json")
DB_PATH = os.path.join(get_app_dir(), "backup_monitor.db")

DEFAULT_CONFIG: dict = {
    # Pasta monitorada. Vazio = o usuário ainda não escolheu (botão 📁).
    "watch_directory": "",
    # Se True, observa também as subpastas.
    "recursive": False,
    # Extensões aceitas ao varrer a pasta.
    "extensions": [".csv", ".txt", ".xlsx", ".xlsm", ".xls"],
    # Nome exato do cabeçalho de cada coluna. None = detecção automática.
    "column_map": {
        "name": None,    # nome do job/servidor/tarefa
        "status": None,  # resultado (Success/Failed/...)
        "date": None,    # data de execução
    },
    # Classificação manual de status: texto em minúsculas -> Success,
    # Failed, Warning ou Other. Ex.: {"backup parcial": "Warning"}
    "status_overrides": {},
    # Intervalo de atualização automática do dashboard, em minutos.
    "refresh_interval_minutes": 5,
}


def load_config() -> dict:
    """Carrega o ``config.json``, completando chaves ausentes com os padrões."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)

    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            user_cfg = json.load(f)
    except FileNotFoundError:
        return cfg
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Erro lendo %s: %s. Usando configuração padrão.", CONFIG_PATH, exc)
        return cfg

    for key, value in user_cfg.items():
        if key == "column_map" and isinstance(value, dict):
            cfg["column_map"].update(value)
        else:
            cfg[key] = value
    return cfg


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except OSError as exc:
        log.error("Erro salvando %s: %s", CONFIG_PATH, exc)
