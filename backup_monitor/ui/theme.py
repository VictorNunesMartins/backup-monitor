"""Paleta de cores e folhas de estilo (QSS) da interface.

Centralizar tudo aqui permite ajustar o visual sem caçar valores
espalhados pelos widgets.
"""

from dataclasses import dataclass

from backup_monitor.status import FAILED, OTHER, SUCCESS, WARNING

# --------------------------------------------------------------------------
# Paleta
# --------------------------------------------------------------------------

BG_TOP = "#0B1020"
BG_BOTTOM = "#070A12"

TEXT = "#E8EEF8"
TEXT_MUTED = "#AAB4C3"

CYAN = "#00D8FF"
GREEN = "#00FF9A"
ORANGE = "#FF9F1A"
RED = "#FF3B3B"

SHADOW = "#0A1020"


@dataclass(frozen=True)
class StatusStyle:
    """Como cada status canônico aparece na tela."""

    label: str
    icon: str
    color: str
    row_background: str


STATUS_STYLES: dict[str, StatusStyle] = {
    SUCCESS: StatusStyle("SUCESSO", "✓", GREEN, "rgba(0, 255, 154, 10)"),
    WARNING: StatusStyle("AVISO", "⚠", ORANGE, "rgba(255, 159, 26, 16)"),
    FAILED: StatusStyle("FALHA", "⛔", RED, "rgba(255, 59, 59, 14)"),
    OTHER: StatusStyle("OUTRO", "•", TEXT_MUTED, "rgba(170, 180, 195, 6)"),
}


def status_style(status: str) -> StatusStyle:
    return STATUS_STYLES.get(status, STATUS_STYLES[OTHER])


# --------------------------------------------------------------------------
# Folhas de estilo
# --------------------------------------------------------------------------

_CARD_GRADIENT = """
    qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(18, 26, 42, 235),
        stop:1 rgba(16, 24, 39, 235))
"""

WINDOW_QSS = f"""
QMainWindow {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {BG_TOP}, stop:1 {BG_BOTTOM});
}}
QFrame#MainCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(18, 26, 42, 240),
        stop:1 rgba(12, 16, 28, 240));
    border-radius: 16px;
    border: 1px solid rgba(255, 255, 255, 10);
}}
QLabel#Title {{
    color: {TEXT};
    font-size: 26px;
    font-weight: 650;
}}
QFrame#TitleAccent {{
    background: rgba(0, 216, 255, 160);
    border-radius: 2px;
}}
QLabel#Muted {{
    color: {TEXT_MUTED};
    font-size: 12px;
}}
QLabel#ReportLabel {{
    color: rgba(170, 180, 195, 220);
    font-size: 12px;
    font-weight: 600;
}}
QToolButton#IconButton {{
    border: 1px solid rgba(30, 42, 64, 160);
    border-radius: 10px;
    color: rgba(170, 180, 195, 220);
    background: rgba(255, 255, 255, 6);
}}
QToolButton#IconButton:hover {{
    background: rgba(255, 255, 255, 10);
    color: {TEXT};
}}
QPushButton#PeriodButton {{
    color: rgba(170, 180, 195, 230);
    background: rgba(255, 255, 255, 6);
    border: 1px solid rgba(30, 42, 64, 160);
    border-radius: 10px;
    padding: 6px 10px;
    font-weight: 600;
}}
QPushButton#PeriodButton:hover {{
    background: rgba(255, 255, 255, 10);
    color: {TEXT};
}}
QPushButton#PeriodButton:checked {{
    border: 1px solid rgba(0, 216, 255, 220);
    color: {CYAN};
    background: rgba(0, 216, 255, 12);
}}
QStackedWidget {{
    background: transparent;
    border: none;
}}
QTableWidget {{
    background: transparent;
    border: none;
    color: {TEXT};
    font-size: 12px;
}}
QHeaderView::section {{
    background: rgba(22, 32, 50, 200);
    color: rgba(170, 180, 195, 230);
    border: none;
    padding: 10px 12px;
    font-size: 11px;
    font-weight: 700;
}}
QTableWidget::item {{
    padding: 10px;
    border-bottom: 1px solid rgba(30, 42, 64, 120);
}}
"""

PANEL_QSS = f"""
QFrame#Panel {{
    background: {_CARD_GRADIENT};
    border-radius: 16px;
    border: 1px solid rgba(30, 42, 64, 180);
}}
"""


def kpi_card_qss(accent: str) -> str:
    return f"""
QFrame#KpiCard {{
    background: {_CARD_GRADIENT};
    border-radius: 14px;
    border: 1px solid rgba(30, 42, 64, 180);
}}
QLabel#KpiTitle {{
    color: {TEXT_MUTED};
    font-size: 12px;
    letter-spacing: 0.3px;
}}
QLabel#KpiValue {{
    font-size: 34px;
    font-weight: 700;
}}
QLabel#KpiIcon {{
    color: {accent};
    font-size: 26px;
    font-weight: 700;
}}
"""


ALERT_BANNER_QSS = """
QFrame#AlertBanner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(255, 59, 59, 235), stop:1 rgba(200, 30, 30, 235));
    border-radius: 12px;
    border: 1px solid rgba(255, 130, 130, 235);
}
QLabel { color: #FFFFFF; }
QLabel#AlertIcon { font-size: 22px; }
QLabel#AlertMsg { font-size: 14px; font-weight: 700; }
QToolButton {
    border: none;
    color: #FFFFFF;
    font-size: 14px;
    background: transparent;
}
QToolButton:hover { color: #FFD7D7; }
"""
