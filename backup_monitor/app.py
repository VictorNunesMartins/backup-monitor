"""Inicialização do aplicativo."""

import logging
import sys

from PyQt6.QtWidgets import QApplication

from backup_monitor import APP_NAME


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Importado aqui para o logging já estar configurado
    from backup_monitor.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    window = MainWindow()
    window.showMaximized()
    sys.exit(app.exec())
