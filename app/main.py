"""
XAUUSD News Monitor — entry point.

Run with:  python -m app.main
(or the packaged .exe built via PyInstaller — see README.md)
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.database import db
from app.gui.main_window import MainWindow
from app.gui.theme import DARK_STYLESHEET
from app.utils.logger import get_logger

logger = get_logger(__name__)


def main() -> int:
    db.init_db()  # ensure schema exists before the GUI/backend thread touch it

    app = QApplication(sys.argv)
    app.setApplicationName("XAUUSD News Monitor")
    app.setStyleSheet(DARK_STYLESHEET)

    window = MainWindow()
    window.show()

    logger.info("XAUUSD News Monitor started.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
