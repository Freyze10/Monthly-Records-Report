import datetime

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from services import audit

ROW_LIMIT = 500
DETAILS_COLUMN = 3
MIN_ROW_HEIGHT = 36
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


class AuditPage(QWidget):
    """Admin-only audit trail: search box, table and Excel export."""

    def __init__(self, user, parent=None):
        super().__init__(parent)
        self.user = user

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search timestamp, username, action, details or department...")
        self.txt_search.setClearButtonEnabled(True)
        btn_refresh = QPushButton("Refresh")
        btn_refresh.setProperty("variant", "secondary")
        btn_refresh.clicked.connect(self.load)
        btn_export = QPushButton("Export to Excel")
        btn_export.clicked.connect(self.export)
        top.addWidget(self.txt_search, 1)
        top.addWidget(btn_refresh)
        top.addWidget(btn_export)
        layout.addLayout(top)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(audit.HEADERS)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        # long details wrap onto more lines; rows grow/shrink as the window is resized
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.table.verticalHeader().setMinimumSectionSize(MIN_ROW_HEIGHT)
        layout.addWidget(self.table, 1)

        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("hint")
        layout.addWidget(self.lbl_count)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.load)
        self.txt_search.textChanged.connect(lambda _t: self._timer.start())

        # re-fit the row heights shortly after the window / column widths change
        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.setInterval(25)
        self._refit_timer.timeout.connect(self._fit_rows)
        self.table.horizontalHeader().sectionResized.connect(lambda *_: self._refit_timer.start())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refit_timer.start()

    def _fit_rows(self):
        """Wrap long details onto more lines (rows grow to fit) and center them while wrapped;
        details that fit on one line keep the normal row height and stay left-aligned."""
        table = self.table
        metrics = table.fontMetrics()
        available = max(table.columnWidth(DETAILS_COLUMN) - 16, 40)      # minus the cell margins
        flags = Qt.TextFlag.TextWordWrap.value | Qt.TextFlag.TextWrapAnywhere.value
        one_line = metrics.height() + 2
        for row in range(table.rowCount()):
            item = table.item(row, DETAILS_COLUMN)
            if item is None:
                continue
            needed = metrics.boundingRect(0, 0, available, 100000, flags, item.text()).height()
            item.setTextAlignment(LEFT)
            table.setRowHeight(row, max(MIN_ROW_HEIGHT, needed + 16))

    def load(self):
        try:
            rows, total = audit.search(self.user, self.txt_search.text(), limit=ROW_LIMIT)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Audit trail", str(exc))
            return
        self.table.setRowCount(len(rows))
        for r, (ts, username, action, details, department) in enumerate(rows):
            values = [ts.strftime("%Y-%m-%d %H:%M:%S"), username, action, details, department]
            for c, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                cell.setTextAlignment(LEFT)
                self.table.setItem(r, c, cell)
        shown = f"Showing the latest {len(rows)} of {total} matching entries" \
            if total > len(rows) else f"{total} entries"
        self.lbl_count.setText(shown)
        self._fit_rows()

    def export(self):
        stamp = datetime.date.today().strftime("%Y%m%d")
        path, _ = QFileDialog.getSaveFileName(self, "Export audit trail",
                                              f"audit_trail_{stamp}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            rows, total = audit.search(self.user, self.txt_search.text(), limit=None)
            audit.export_xlsx(rows, path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        audit.log("AUDIT_EXPORTED", f"{total} entries to {path}", self.user["id"])
        QMessageBox.information(self, "Export", f"{total} entries exported.")
