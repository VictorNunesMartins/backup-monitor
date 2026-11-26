"""Componentes visuais reutilizáveis do dashboard."""

from dataclasses import dataclass

from PyQt6.QtCore import QLineF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from backup_monitor.ui import theme


def add_glow(widget: QWidget, color: str, blur: int = 28, y_offset: int = 0,
             strength: float = 1.0) -> None:
    """Efeito de brilho "neon" usando uma sombra colorida."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y_offset)
    glow = QColor(color)
    glow.setAlphaF(min(1.0, max(0.05, strength)))
    effect.setColor(glow)
    widget.setGraphicsEffect(effect)


def icon_button(text: str, tooltip: str) -> QToolButton:
    """Botão quadrado com ícone, usado no cabeçalho."""
    button = QToolButton()
    button.setObjectName("IconButton")
    button.setText(text)
    button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setFixedSize(34, 34)
    return button


class Panel(QFrame):
    """Painel com fundo em gradiente e sombra, que agrupa conteúdo."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Panel")
        self.setStyleSheet(theme.PANEL_QSS)
        add_glow(self, theme.SHADOW, blur=48, y_offset=14, strength=0.95)


class KpiCard(QFrame):
    """Card de indicador: título, valor grande e ícone colorido."""

    def __init__(self, title: str, icon: str, accent: str, value_color: str | None = None):
        super().__init__()
        self.setObjectName("KpiCard")
        self.setMinimumHeight(110)
        self.setStyleSheet(theme.kpi_card_qss(accent))
        add_glow(self, accent, blur=42, y_offset=10, strength=0.55)

        self._title = QLabel(title, objectName="KpiTitle")
        self._value = QLabel("0", objectName="KpiValue")
        self._value.setStyleSheet(f"color: {value_color or accent};")
        self._icon = QLabel(icon, objectName="KpiIcon")
        self._icon.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setSpacing(6)
        text.addWidget(self._title)
        text.addWidget(self._value)
        text.addStretch(1)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(12)
        layout.addLayout(text, 1)
        layout.addWidget(self._icon)

    def set_value(self, value: int | str) -> None:
        self._value.setText(str(value))


@dataclass
class ChartPoint:
    label: str
    success: int = 0
    warning: int = 0
    failed: int = 0
    other: int = 0

    @property
    def total(self) -> int:
        return self.success + self.warning + self.failed + self.other


class StackedBarChart(QWidget):
    """Gráfico de colunas empilhadas (sucesso/aviso/falha/outros por data)."""

    _PADDING = (42, 18, 16, 28)  # esquerda, topo, direita, base
    _GRID_LINES = 4
    _SEGMENTS = (
        ("success", theme.GREEN),
        ("warning", theme.ORANGE),
        ("failed", theme.RED),
        ("other", theme.TEXT_MUTED),
    )

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._points: list[ChartPoint] = []
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_points(self, points: list[ChartPoint]) -> None:
        self._points = points
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (API do Qt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if not self._points:
            painter.setPen(QColor(170, 180, 195, 160))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sem dados para o período")
            return

        left, top, right, bottom = self._PADDING
        r = self.rect()
        plot = QRectF(r.left() + left, r.top() + top,
                      r.width() - left - right, r.height() - top - bottom)
        max_total = max(1, max(p.total for p in self._points))

        self._draw_grid(painter, plot, max_total, left)
        self._draw_bars(painter, plot, max_total, bottom)

    def _draw_grid(self, painter: QPainter, plot: QRectF, max_total: int, label_width: int) -> None:
        grid_pen = QPen(QColor(255, 255, 255, 18))
        label_color = QColor(170, 180, 195, 180)

        for i in range(self._GRID_LINES + 1):
            fraction = i / self._GRID_LINES
            y = plot.bottom() - plot.height() * fraction

            painter.setPen(grid_pen)
            painter.drawLine(QLineF(plot.left(), y, plot.right(), y))

            painter.setPen(label_color)
            painter.drawText(
                QRectF(0, y - 8, label_width - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(round(max_total * fraction)),
            )

    def _draw_bars(self, painter: QPainter, plot: QRectF, max_total: int,
                   label_height: int) -> None:
        count = len(self._points)
        slot = plot.width() / count
        bar_width = max(8.0, slot * 0.55)
        label_every = 3 if count > 24 else 2 if count > 12 else 1

        for i, point in enumerate(self._points):
            x = plot.left() + i * slot + (slot - bar_width) / 2
            y = plot.bottom()

            for attr, color in self._SEGMENTS:
                value = getattr(point, attr)
                if value > 0:
                    height = plot.height() * value / max_total
                    painter.fillRect(QRectF(x, y - height, bar_width, height), QColor(color))
                    y -= height

            if i % label_every == 0:
                painter.setPen(QColor(170, 180, 195, 190))
                painter.drawText(
                    QRectF(x - 6, plot.bottom() + 4, bar_width + 12, label_height - 4),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                    point.label,
                )


class AlertBanner(QFrame):
    """Faixa vermelha exibida quando o último relatório tem falhas ou avisos."""

    _MAX_NAMES = 4

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("AlertBanner")
        self.setStyleSheet(theme.ALERT_BANNER_QSS)
        self.setVisible(False)
        add_glow(self, theme.RED, blur=36, strength=0.95)

        icon = QLabel("⚠", objectName="AlertIcon")
        self._message = QLabel("", objectName="AlertMsg")
        self._message.setWordWrap(True)

        close = QToolButton()
        close.setText("✕")
        close.setToolTip("Dispensar alerta")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.setFixedSize(28, 28)
        close.clicked.connect(self.hide_alert)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 12, 12)
        layout.setSpacing(12)
        layout.addWidget(icon)
        layout.addWidget(self._message, 1)
        layout.addWidget(close)

    def show_alert(self, failed: int, warning: int, job_names: list[str]) -> None:
        parts = []
        if failed:
            parts.append(f"{failed} com FALHA")
        if warning:
            parts.append(f"{warning} com AVISO")

        preview = ", ".join(job_names[: self._MAX_NAMES])
        if len(job_names) > self._MAX_NAMES:
            preview += f" (+{len(job_names) - self._MAX_NAMES})"

        self._message.setText(f"Atenção! {' e '.join(parts)} no último relatório: {preview}")
        self.setVisible(True)

    def hide_alert(self) -> None:
        self.setVisible(False)
