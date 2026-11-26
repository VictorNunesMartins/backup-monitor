import math

import pytest

from backup_monitor.status import FAILED, OTHER, SUCCESS, WARNING, normalize_status


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Success", SUCCESS),
        ("Sucesso", SUCCESS),
        ("OK", SUCCESS),
        ("Concluído", SUCCESS),
        ("Failed", FAILED),
        ("Falha", FAILED),
        ("ERRO", FAILED),
        ("Warning", WARNING),
        ("Aviso", WARNING),
        ("Atenção", WARNING),
        ("Completed with warnings", WARNING),
        ("Concluído com avisos", WARNING),
        ("Completed with errors", FAILED),
        ("", OTHER),
        (None, OTHER),
        (math.nan, OTHER),
        ("qualquer coisa", OTHER),
    ],
)
def test_normalize_status(raw, expected):
    assert normalize_status(raw) == expected


def test_overrides_take_priority():
    overrides = {"backup parcial": "warning", "ignorado": "nada"}
    assert normalize_status("Backup Parcial", overrides) == WARNING
    assert normalize_status("ignorado", overrides) == OTHER
