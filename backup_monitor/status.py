"""Normalização de status de backup (português e inglês).

Qualquer texto de status — ``"Sucesso"``, ``"Completed"``, ``"Falhou"``,
``"Completed with warnings"`` — é convertido para um dos quatro status
canônicos usados pelo restante do app.
"""

import math
import re
import unicodedata
from collections.abc import Mapping

SUCCESS = "Success"
FAILED = "Failed"
WARNING = "Warning"
OTHER = "Other"

CANONICAL_STATUSES = (SUCCESS, FAILED, WARNING, OTHER)
ALERT_STATUSES = (FAILED, WARNING)

# Sinônimos já normalizados (minúsculas, sem acento, sem espaços).
STATUS_SYNONYMS: dict[str, set[str]] = {
    SUCCESS: {
        "success", "successful", "succeeded", "sucesso", "ok", "completed",
        "complete", "concluido", "concluida", "exito", "finalizado", "good",
        "passed", "protected", "protegido",
    },
    FAILED: {
        "failed", "failure", "fail", "falha", "falhou", "error", "erro",
        "critical", "critico", "unprotected", "desprotegido", "expirado",
        "expired", "missed", "aborted", "abortado", "cancelado", "canceled",
        "cancelled",
    },
    WARNING: {
        "warning", "warn", "aviso", "atencao", "alerta", "partial",
        "parcial", "pending", "pendente", "degraded", "degradado",
    },
}

# Ordem usada na busca por substring: um problema nunca é mascarado
# por uma palavra de sucesso no mesmo texto.
_SUBSTRING_PRIORITY = (FAILED, WARNING, SUCCESS)


def normalize_text(value: object) -> str:
    """Minúsculas, sem acentos, sem espaços/underscores/hífens."""
    text = unicodedata.normalize("NFKD", str(value).strip().lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[\s_\-]+", "", text)


def _is_missing(value: object) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def normalize_status(raw: object, overrides: Mapping[str, str] | None = None) -> str:
    """Converte um status qualquer em ``Success``/``Failed``/``Warning``/``Other``.

    ``overrides`` mapeia textos (em minúsculas) para um status canônico e
    tem prioridade sobre o dicionário padrão.
    """
    if _is_missing(raw):
        return OTHER

    key = str(raw).strip().lower()
    if overrides and key in overrides:
        forced = str(overrides[key]).strip().capitalize()
        return forced if forced in CANONICAL_STATUSES else OTHER

    norm = normalize_text(raw)
    if not norm:
        return OTHER

    for canonical, synonyms in STATUS_SYNONYMS.items():
        if norm in synonyms:
            return canonical

    # Textos compostos, ex.: "Completed with warnings" -> Warning
    for canonical in _SUBSTRING_PRIORITY:
        if any(syn in norm for syn in STATUS_SYNONYMS[canonical]):
            return canonical

    return OTHER


def looks_like_status(value: object) -> bool:
    return normalize_status(value) != OTHER
