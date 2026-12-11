"""Monthly Report Sender - entry point: create tables, log in, open the main window."""
import sys

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from db.config import DB_CONFIG
from db.database import init_schema
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.styles import build_style


def main():
    QCoreApplication.setOrganizationName("MBPI")
    QCoreApplication.setApplicationName("MonthlyReportSender")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(build_style())

    try:
        init_schema()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(
            None, "Database error",
            f"Cannot connect to the database '{DB_CONFIG['dbname']}' on "
            f"{DB_CONFIG['host']}:{DB_CONFIG['port']}.\n\n{exc}")
        return 1

    login = LoginDialog()
    if login.exec() != QDialog.DialogCode.Accepted:
        return 0

    window = MainWindow(login.user)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
