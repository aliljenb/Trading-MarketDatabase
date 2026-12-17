"""Entry point: `python -m market_database.api.desktop`."""

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from market_database.api.desktop.composition import build_main_window
from market_database.application.errors import PersistenceError
from market_database.infrastructure.settings import MissingSetting, Settings


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        settings = Settings.from_env()
    except MissingSetting as error:
        QMessageBox.critical(None, "Missing setting", str(error))
        return 1
    try:
        window = build_main_window(settings)
    except PersistenceError as error:
        QMessageBox.critical(None, "Could not open the Market Database", str(error))
        return 1
    window.show()
    window.start()
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
