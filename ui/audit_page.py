import datetime

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QTableView, QVBoxLayout, QWidget)

from services import audit

PAGE_SIZE = 500            # rows loaded at a time; the next chunk loads when you scroll to the end
DETAILS_COLUMN = 3
MIN_ROW_HEIGHT = 36
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


class AuditModel(QAbstractTableModel):
    """Audit entries, loaded from the database in chunks (newest first)."""

    error = pyqtSignal(str)
    summaryChanged = pyqtSignal()          # loaded count / total changed

    def __init__(self, user, parent=None):
        super().__init__(parent)
        self.user = user
        self._rows = []                    # (timestamp text, username, action, details, department, ts, id)
        self._total = 0
        self._text = ""
        self._done = True

    # ---- loading ----
    @staticmethod
    def _prepare(row):
        ts, username, action, details, department, entry_id = row
        return (ts.strftime("%Y-%m-%d %H:%M:%S"), username, action, details, department, ts, entry_id)

    def reload(self, text):
        """Start again with the first chunk for this search text."""
        failure = None
        self.beginResetModel()
        self._rows, self._total, self._text, self._done = [], 0, (text or "").strip(), True
        try:
            rows, total = audit.search(self.user, self._text, limit=PAGE_SIZE)
            self._rows = [self._prepare(r) for r in rows]
            self._total = total
            self._done = len(rows) < PAGE_SIZE
        except Exception as exc:  # noqa: BLE001
            failure = str(exc)
        self.endResetModel()
        self.summaryChanged.emit()
        if failure:
            self.error.emit(failure)

    def canFetchMore(self, parent=QModelIndex()):
        return not parent.isValid() and not self._done

    def fetchMore(self, parent=QModelIndex()):
        """Called by the view when you scroll to the end: load the next chunk."""
        if parent.isValid() or self._done or not self._rows:
            return
        last = self._rows[-1]
        try:
            rows, _ = audit.search(self.user, self._text, limit=PAGE_SIZE,
                                   before=(last[5], last[6]), with_total=False)
        except Exception as exc:  # noqa: BLE001
            self._done = True
            self.error.emit(str(exc))
            return
        if rows:
            first = len(self._rows)
            self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
            self._rows.extend(self._prepare(r) for r in rows)
            self.endInsertRows()
        self._done = len(rows) < PAGE_SIZE
        self.summaryChanged.emit()

    @property
    def total(self):
        return self._total

    def details(self, row):
        return self._rows[row][DETAILS_COLUMN]

    # ---- model interface ----
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(audit.HEADERS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._rows[index.row()][index.column()]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(LEFT.value)
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return audit.HEADERS[section]
        return None


class AuditPage(QWidget):
    """Admin-only audit trail: search box, table and Excel export."""

    def __init__(self, user, parent=None):
        super().__init__(parent)
        self.user = user
        self._custom_rows = set()          # rows that are taller than normal (wrapped details)
        self._fitted = None                # (details column width, row count) of the last full fit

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

        self.model = AuditModel(user, self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        # long details wrap onto more lines; rows grow/shrink as the window is resized
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)

        rows_header = self.table.verticalHeader()
        rows_header.setVisible(False)
        rows_header.setDefaultSectionSize(MIN_ROW_HEIGHT)
        rows_header.setMinimumSectionSize(MIN_ROW_HEIGHT)
        rows_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)   # heights are set in _fit_rows

        header = self.table.horizontalHeader()
        metrics = self.table.fontMetrics()
        widths = {0: metrics.horizontalAdvance("2026-12-12 10:54:14") + 30, 1: 140,
                  2: metrics.horizontalAdvance("EMAIL_WRONG_PASSWORD") + 30, 4: 110}
        for column in (0, 1, 2, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(column, widths[column])
        header.setSectionResizeMode(DETAILS_COLUMN, QHeaderView.ResizeMode.Stretch)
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
        header.sectionResized.connect(lambda *_: self._refit_timer.start())

        self.model.modelReset.connect(self._on_reset)
        self.model.rowsInserted.connect(lambda _parent, first, _last: self._fit_rows(first))
        self.model.summaryChanged.connect(self._update_count)
        self.model.error.connect(lambda message: QMessageBox.critical(self, "Audit trail", message))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refit_timer.start()

    # ---- row heights ----
    def _on_reset(self):
        self._custom_rows.clear()
        self._fitted = None
        self._fit_rows()

    def _fit_rows(self, start=0):
        """Wrap long details onto more lines (the row grows to fit); details that fit on one line
        keep the normal row height. Only rows from `start` on are looked at (new chunk)."""
        count = self.model.rowCount()
        available = max(self.table.columnWidth(DETAILS_COLUMN) - 16, 40)     # minus the cell margins
        if start == 0 and self._fitted == (available, count):
            return
        if start == 0:
            self._fitted = (available, count)
        metrics = self.table.fontMetrics()
        flags = Qt.TextFlag.TextWordWrap.value | Qt.TextFlag.TextWrapAnywhere.value

        wrapped = {}
        for row in range(start, count):
            text = self.model.details(row)
            if metrics.horizontalAdvance(text) > available:              # quick check: most rows fit
                needed = metrics.boundingRect(0, 0, available, 100000, flags, text).height()
                height = max(MIN_ROW_HEIGHT, needed + 16)
                if height > MIN_ROW_HEIGHT:
                    wrapped[row] = height

        header = self.table.verticalHeader()
        self.table.setUpdatesEnabled(False)
        try:
            for row, height in wrapped.items():
                if header.sectionSize(row) != height:
                    header.resizeSection(row, height)
            for row in [r for r in self._custom_rows if r >= start and r < count and r not in wrapped]:
                header.resizeSection(row, MIN_ROW_HEIGHT)                # fits on one line again
        finally:
            self.table.setUpdatesEnabled(True)
        self._custom_rows = {r for r in self._custom_rows if r < start} | set(wrapped)

    # ---- data ----
    def _update_count(self):
        loaded, total = self.model.rowCount(), self.model.total
        if loaded < total:
            self.lbl_count.setText(f"Showing {loaded:,} of {total:,} matching entries "
                                   "- scroll down to load more")
        else:
            self.lbl_count.setText(f"{total:,} entries")

    def load(self):
        self.model.reload(self.txt_search.text())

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
        QMessageBox.information(self, "Export", f"{total:,} entries exported.")
