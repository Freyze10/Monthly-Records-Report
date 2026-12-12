from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView,
                             QLabel, QMessageBox, QPushButton, QTableWidget, QVBoxLayout)

from services.customers import clean_name, norm
from ui.widgets import CopyField, NoWheelComboBox


class CustomerDialog(QDialog):
    """Confirm the correct customer name (and process for sales) for every new spelling."""

    def __init__(self, items, index, process_options, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirm Customer Names")
        self.resize(940, 540)
        self.items = items
        self.index = index
        self.process_options = list(process_options)
        self._decisions = None
        self._forced = [False] * len(items)
        show_process = any(i.needs_process for i in items)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        title = QLabel(f"{len(items)} customer name(s) need to be confirmed")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)
        hint = QLabel("Type or pick the correct customer name. Click a name in the first column to "
                      "copy it (Ctrl+C) and paste it into the correct name. Rename different "
                      "spellings (e.g. \"SMYPC\", \"SMYPC - Laguna\") to the same correct name to "
                      "group them as one customer. Names confirmed here are remembered and will not "
                      "be asked again.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        if any(i.known for i in items):
            legend = QLabel("Highlighted names are customers already in the database. "
                            "You can still change them.")
            legend.setObjectName("hint")
            legend.setStyleSheet("background: #D5F5EE; border: 1px solid #8FD3C6; "
                                 "border-radius: 6px; padding: 4px 8px;")
            layout.addWidget(legend)

        self.table = QTableWidget(len(items), 3)
        self.table.setHorizontalHeaderLabels(["Name in system", "Correct customer name", "Process"])
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnHidden(2, not show_process)

        self.name_combos, self.process_combos = [], []
        names = index.names()
        for row, item in enumerate(items):
            self.table.setCellWidget(row, 0, CopyField(item.raw))

            name_combo = NoWheelComboBox()
            name_combo.setEditable(True)
            name_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            name_combo.addItems(names)
            name_combo.setEditText(item.suggestion or item.raw)
            name_combo.lineEdit().setCursorPosition(0)       # long names start at their beginning
            name_combo.setProperty("known", item.known)      # highlighted, but still editable
            self.table.setCellWidget(row, 1, name_combo)
            self.name_combos.append(name_combo)

            proc_combo = NoWheelComboBox()
            proc_combo.addItems(self.process_options)
            proc_combo.setPlaceholderText("-- select --")
            proc_combo.setCurrentIndex(-1)
            proc_combo.setMinimumWidth(190)
            self.table.setCellWidget(row, 2, proc_combo)
            self.process_combos.append(proc_combo)

            name_combo.editTextChanged.connect(lambda _t, r=row: self._sync_process(r))
            self._sync_process(row)
        layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setProperty("variant", "secondary")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Save && Continue")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._on_accept)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_ok)
        layout.addLayout(buttons)

    # ------------------------------------------------------------------
    def _sync_process(self, row):
        """Lock the process when the chosen customer already has one."""
        item, combo = self.items[row], self.process_combos[row]
        if not item.needs_process:
            combo.setEnabled(False)
            return
        typed = clean_name(self.name_combos[row].currentText())
        canonical = self.index.canonical_for(typed)
        existing = self.index.process_for(canonical) if canonical else ""
        if existing:
            pos = combo.findText(existing)
            if pos < 0:
                combo.addItem(existing)
                pos = combo.findText(existing)
            combo.setCurrentIndex(pos)
            combo.setEnabled(False)
            self._forced[row] = True
        else:
            if self._forced[row]:
                combo.setCurrentIndex(-1)
                self._forced[row] = False
            combo.setEnabled(True)

    def _on_accept(self):
        decisions, per_customer = [], {}
        for row, item in enumerate(self.items):
            typed = clean_name(self.name_combos[row].currentText())
            if not typed:
                QMessageBox.warning(self, "Customer names", f"Enter the correct name for:\n{item.raw}")
                return
            canonical = self.index.canonical_for(typed) or typed
            process = ""
            if item.needs_process:
                process = (self.index.process_for(canonical)
                           or self.process_combos[row].currentText().strip())
                if not process:
                    QMessageBox.warning(self, "Customer names",
                                        f"Choose a process for:\n{canonical}")
                    return
            key = norm(canonical)
            prev = per_customer.get(key)
            if prev and process and prev[1] and prev[1].upper() != process.upper():
                QMessageBox.warning(
                    self, "Customer names",
                    f"\"{canonical}\" has two different processes ({prev[1]} / {process}).\n"
                    "Please use the same process for the same customer.")
                return
            per_customer[key] = (canonical, process or (prev[1] if prev else ""))
            decisions.append({"raw": item.raw, "canonical": canonical, "process": process})
        self._decisions = decisions
        self.accept()

    def decisions(self):
        return self._decisions
