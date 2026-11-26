"""Janela principal do dashboard."""

import logging
import os
from datetime import datetime

import pandas as pd
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from backup_monitor import APP_NAME
from backup_monitor.config import load_config, save_config
from backup_monitor.database import initialize_db, load_history
from backup_monitor.status import FAILED, SUCCESS, WARNING
from backup_monitor.ui import theme
from backup_monitor.ui.widgets import (
    AlertBanner,
    ChartPoint,
    KpiCard,
    Panel,
    StackedBarChart,
    add_glow,
    icon_button,
)
from backup_monitor.watcher import FolderMonitor

log = logging.getLogger(__name__)

DATE_FORMAT = "%d/%m/%Y"

# Períodos: id do botão -> (rótulo, quantidade de relatórios; 0 = só o mais recente)
PERIODS = {0: "Mais recente", 7: "7 relatórios", 30: "30 relatórios"}

# Páginas do QStackedWidget
PAGE_TABLE, PAGE_CHART_7, PAGE_CHART_30 = range(3)

TABLE_COLUMNS = ("#", "Nome do Job", "Status", "Data", "Arquivo")

# Ordem das linhas na tabela: problemas primeiro
_STATUS_ORDER = {FAILED: 0, WARNING: 1, SUCCESS: 2}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1500, 900)
        self.setStyleSheet(theme.WINDOW_QSS)

        self.config = load_config()
        self.period = 0  # 0 = relatório mais recente

        self._build_ui()

        initialize_db()
        self.monitor = FolderMonitor(on_file_processed=lambda _path: self.refresh())
        self._update_folder_label()

        folder = self.watch_directory
        if folder and os.path.isdir(folder):
            self.monitor.start(folder, self.config)

        interval_min = max(1, int(self.config.get("refresh_interval_minutes", 5)))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(interval_min * 60_000)

        self.refresh()

    @property
    def watch_directory(self) -> str:
        return self.config.get("watch_directory") or ""

    # ------------------------------------------------------------------
    # Montagem da interface
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        card = QFrame(objectName="MainCard")
        add_glow(card, "#000000", blur=60, y_offset=18, strength=0.9)

        content = QVBoxLayout(card)
        content.setContentsMargins(22, 20, 22, 22)
        content.setSpacing(16)
        content.addLayout(self._build_header())

        self.alert_banner = AlertBanner()
        content.addWidget(self.alert_banner)
        content.addLayout(self._build_kpis())
        content.addWidget(self._build_details_panel(), 1)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(26, 26, 26, 26)
        root.addWidget(card)
        self.setCentralWidget(central)

    def _build_header(self) -> QHBoxLayout:
        title = QLabel(APP_NAME, objectName="Title")
        accent = QFrame(objectName="TitleAccent")
        accent.setFixedSize(68, 3)

        title_box = QVBoxLayout()
        title_box.setSpacing(6)
        title_box.addWidget(title)
        title_box.addWidget(accent, alignment=Qt.AlignmentFlag.AlignLeft)

        self.folder_label = QLabel(objectName="Muted")
        self.folder_label.setMaximumWidth(420)
        self.last_update_label = QLabel("Última atualização: -", objectName="Muted")

        folder_btn = icon_button("📁", "Selecionar pasta de relatórios")
        folder_btn.clicked.connect(self.select_folder)
        refresh_btn = icon_button("⟳", "Atualizar agora")
        refresh_btn.clicked.connect(self.refresh)
        self.fullscreen_btn = icon_button("⛶", "Entrar em tela cheia")
        self.fullscreen_btn.clicked.connect(self.toggle_fullscreen)

        header = QHBoxLayout()
        header.setSpacing(14)
        header.addLayout(title_box)
        header.addStretch(1)
        for widget in (self.folder_label, folder_btn, self.last_update_label,
                       refresh_btn, self.fullscreen_btn):
            header.addWidget(widget)
        return header

    def _build_kpis(self) -> QHBoxLayout:
        self.kpi_total = KpiCard("Total de Jobs", "🖥", theme.CYAN, value_color=theme.TEXT)
        self.kpi_success = KpiCard("Sucesso", "✓", theme.GREEN)
        self.kpi_failed = KpiCard("Falhas", "⛔", theme.RED)
        self.kpi_warning = KpiCard("Avisos", "⚠", theme.ORANGE)

        row = QHBoxLayout()
        row.setSpacing(14)
        for card in (self.kpi_total, self.kpi_success, self.kpi_failed, self.kpi_warning):
            row.addWidget(card, 1)
        return row

    def _build_details_panel(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        toolbar.addWidget(QLabel("🔍", objectName="ReportLabel"))
        self.report_label = QLabel("-", objectName="ReportLabel")
        toolbar.addWidget(self.report_label)
        toolbar.addStretch(1)

        self.period_group = QButtonGroup(self)
        for period_id, text in PERIODS.items():
            button = QPushButton(text, objectName="PeriodButton")
            button.setCheckable(True)
            button.setChecked(period_id == 0)
            button.setFixedHeight(32)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.period_group.addButton(button, period_id)
            toolbar.addWidget(button)
        self.period_group.idClicked.connect(self.set_period)
        layout.addLayout(toolbar)

        self.table = self._build_table()
        self.chart_7 = StackedBarChart()
        self.chart_30 = StackedBarChart()

        self.pages = QStackedWidget()
        for widget in (self.table, self.chart_7, self.chart_30):
            self.pages.addWidget(widget)
        layout.addWidget(self.pages)
        return panel

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(0, len(TABLE_COLUMNS))
        table.setHorizontalHeaderLabels(TABLE_COLUMNS)
        table.horizontalHeaderItem(1).setTextAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        header = table.horizontalHeader()
        for col in range(len(TABLE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return table

    # ------------------------------------------------------------------
    # Ações do usuário
    # ------------------------------------------------------------------
    def _update_folder_label(self) -> None:
        folder = self.watch_directory
        if not folder:
            self.folder_label.setText("Nenhuma pasta selecionada — clique em 📁")
            self.folder_label.setToolTip("")
            return

        metrics = QFontMetrics(self.folder_label.font())
        elided = metrics.elidedText(folder, Qt.TextElideMode.ElideMiddle, 400)
        self.folder_label.setText(f"📂 {elided}")
        self.folder_label.setToolTip(folder)

    def select_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            "Selecione a pasta com os relatórios de backup",
            self.watch_directory or os.path.expanduser("~"),
        )
        if not folder:
            return

        self.config["watch_directory"] = folder
        save_config(self.config)
        self._update_folder_label()
        self.monitor.restart(folder, self.config)
        self.refresh()

    def set_period(self, period: int) -> None:
        self.period = period
        self.refresh()

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showMaximized()
            self.fullscreen_btn.setText("⛶")
            self.fullscreen_btn.setToolTip("Entrar em tela cheia")
        else:
            self.showFullScreen()
            self.fullscreen_btn.setText("🗗")
            self.fullscreen_btn.setToolTip("Sair da tela cheia")

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------
    def _show_page(self) -> None:
        page = {0: PAGE_TABLE, 30: PAGE_CHART_30}.get(self.period, PAGE_CHART_7)
        self.pages.setCurrentIndex(page)

    def _load(self) -> pd.DataFrame:
        df = load_history(watch_directory=self.watch_directory or None)
        if df.empty:
            return df
        df["report_date"] = pd.to_datetime(df["report_date"], errors="coerce").dt.normalize()
        return df.dropna(subset=["report_date"])

    def refresh(self) -> None:
        try:
            df = self._load()
            if df.empty:
                self._render_empty()
                return

            latest_df = df[df["report_date"] == df["report_date"].max()]
            self._update_kpis(latest_df)
            self._update_alert(latest_df)

            if self.period == 0:
                self._update_report_label(latest_df)
                self._update_table(latest_df)
            else:
                dates = (
                    df["report_date"].drop_duplicates().sort_values().tail(self.period).tolist()
                )
                window = df[df["report_date"].isin(dates)]
                self._update_period_label(dates)
                chart = self.chart_30 if self.period == 30 else self.chart_7
                chart.set_points(_chart_points(window, dates))
            self._show_page()
        except Exception:
            log.exception("Erro ao atualizar o dashboard")
            self._render_empty()
        finally:
            now = datetime.now().strftime(f"{DATE_FORMAT} %H:%M:%S")
            self.last_update_label.setText(f"Última atualização: {now}")

    def _update_kpis(self, latest_df: pd.DataFrame) -> None:
        status = latest_df["status"]
        self.kpi_total.set_value(len(latest_df))
        self.kpi_success.set_value(int((status == SUCCESS).sum()))
        self.kpi_failed.set_value(int((status == FAILED).sum()))
        self.kpi_warning.set_value(int((status == WARNING).sum()))

    def _update_alert(self, latest_df: pd.DataFrame) -> None:
        problems = latest_df[latest_df["status"].isin([FAILED, WARNING])]
        if problems.empty:
            self.alert_banner.hide_alert()
            return

        problems = problems.sort_values("status", key=lambda s: s.map(_STATUS_ORDER))
        self.alert_banner.show_alert(
            failed=int((problems["status"] == FAILED).sum()),
            warning=int((problems["status"] == WARNING).sum()),
            job_names=problems["job_name"].astype(str).tolist(),
        )

    def _update_report_label(self, latest_df: pd.DataFrame) -> None:
        date = latest_df["report_date"].iloc[0].strftime(DATE_FORMAT)
        source = os.path.basename(str(latest_df["source_file"].iloc[-1] or ""))
        self.report_label.setText(f"{source} ({date})" if source else date)

    def _update_period_label(self, dates: list) -> None:
        start = pd.Timestamp(dates[0]).strftime(DATE_FORMAT)
        end = pd.Timestamp(dates[-1]).strftime(DATE_FORMAT)
        self.report_label.setText(f"Últimos {len(dates)} relatórios ({start} a {end})")

    def _update_table(self, df: pd.DataFrame) -> None:
        df = (
            df.assign(
                _order=df["status"].map(_STATUS_ORDER).fillna(len(_STATUS_ORDER)),
                _name=df["job_name"].astype(str).str.lower(),
            )
            .sort_values(["_order", "_name"])
            .reset_index(drop=True)
        )

        bold = QFont()
        bold.setBold(True)
        muted = QColor(theme.TEXT_MUTED)

        self.table.setRowCount(len(df))
        for i, row in df.iterrows():
            style = theme.status_style(row["status"])
            source = str(row.get("source_file") or "")
            raw_status = str(row.get("raw_status") or "")

            items = [
                QTableWidgetItem(f"{i + 1:02d}"),
                QTableWidgetItem(str(row["job_name"])),
                QTableWidgetItem(f"{style.icon} {style.label}"),
                QTableWidgetItem(row["report_date"].strftime(DATE_FORMAT)),
                QTableWidgetItem(os.path.basename(source)),
            ]
            idx_item, name_item, status_item, date_item, file_item = items

            idx_item.setForeground(muted)
            name_item.setForeground(QColor(theme.TEXT))
            status_item.setForeground(QColor(style.color))
            status_item.setFont(bold)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if raw_status and raw_status.lower() != str(row["status"]).lower():
                status_item.setToolTip(f"Status original: {raw_status}")
            date_item.setForeground(muted)
            date_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            file_item.setForeground(muted)
            file_item.setToolTip(source)

            for col, item in enumerate(items):
                item.setBackground(QColor(style.row_background))
                self.table.setItem(i, col, item)

        self.table.resizeRowsToContents()

    def _render_empty(self) -> None:
        if self.watch_directory:
            self.report_label.setText("Sem dados na pasta selecionada")
        else:
            self.report_label.setText(
                "Nenhuma pasta selecionada — clique em 📁 para escolher onde estão os relatórios"
            )

        for card in (self.kpi_total, self.kpi_success, self.kpi_failed, self.kpi_warning):
            card.set_value(0)
        self.alert_banner.hide_alert()
        self.table.setRowCount(0)
        self.chart_7.set_points([])
        self.chart_30.set_points([])
        self._show_page()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (API do Qt)
        self.timer.stop()
        self.monitor.stop()
        super().closeEvent(event)


def _chart_points(df: pd.DataFrame, dates: list) -> list[ChartPoint]:
    """Contagem de status por data, na ordem das datas informadas."""
    counts = df.groupby(["report_date", "status"]).size().unstack(fill_value=0)
    points = []
    for date in dates:
        row = counts.loc[date] if date in counts.index else pd.Series(dtype=int)
        success = int(row.get(SUCCESS, 0))
        warning = int(row.get(WARNING, 0))
        failed = int(row.get(FAILED, 0))
        points.append(ChartPoint(
            label=pd.Timestamp(date).strftime("%d/%m"),
            success=success,
            warning=warning,
            failed=failed,
            other=int(row.sum()) - success - warning - failed,
        ))
    return points
