import os
from contextlib import contextmanager

from PyQt6.QtCore import QDate, QSettings, Qt
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDateEdit, QFileDialog,
                             QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QMainWindow, QMessageBox, QPushButton, QTabWidget,
                             QTextEdit, QVBoxLayout, QWidget)

from db.config import DEFAULT_SUBJECT, DEPARTMENT_REPORTS, SEND_PASSWORD
from db.database import get_connection
from reports import REPORT_ORDER, REPORTS
from services import audit
from services.workflow import (build_attachments, collect_new_records, resolve_customers,
                               row_counts, save_records)
from ui.audit_page import AuditPage
from ui.customer_dialog import CustomerDialog
from utils.emailer import load_credentials, parse_recipients, send_report_email


class MainWindow(QMainWindow):
    def __init__(self, user):
        super().__init__()
        self.user = user
        self.is_admin = user["department"] == "Admin"
        self.allowed = DEPARTMENT_REPORTS.get(user["department"], [])
        self._skipped = []

        self.setWindowTitle("Monthly Report Sender")
        self.resize(860, 820)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        root.addWidget(self._build_banner())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_reports_tab(), "Reports")
        self.audit_page = None
        if self.is_admin:
            self.audit_page = AuditPage(user)
            self.tabs.addTab(self.audit_page, "Audit Trail")
            self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("status")
        root.addWidget(self.lbl_status)

        self._load_saved_fields()
        self._refresh_attachments()

    # ------------------------------------------------------------------ layout
    def _build_banner(self):
        banner = QFrame()
        banner.setObjectName("banner")
        row = QHBoxLayout(banner)
        row.setContentsMargins(18, 12, 18, 12)
        left = QVBoxLayout()
        title = QLabel("Monthly Report Sender")
        title.setObjectName("bannerTitle")
        sub = QLabel("Masterbatch Philippines, Inc.")
        sub.setObjectName("bannerSub")
        left.addWidget(title)
        left.addWidget(sub)
        right = QVBoxLayout()
        who = QLabel(self.user["full_name"])
        who.setAlignment(Qt.AlignmentFlag.AlignRight)
        who.setStyleSheet("font-weight: 600;")
        dept = QLabel(f"{self.user['department']} department")
        dept.setObjectName("bannerSub")
        dept.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(who)
        right.addWidget(dept)
        row.addLayout(left)
        row.addStretch(1)
        row.addLayout(right)
        return banner

    def _build_reports_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 8, 14, 12)
        layout.setSpacing(6)

        # reports (checkboxes are editable for Admin only)
        box = QGroupBox("Reports")
        box_layout = QVBoxLayout(box)
        row = QHBoxLayout()
        self.checks = {}
        for key in REPORT_ORDER:
            if not self.is_admin and key not in self.allowed:
                continue
            chk = QCheckBox(REPORTS[key].label)
            chk.setChecked(True)
            chk.setEnabled(self.is_admin)
            chk.toggled.connect(lambda _checked: self._refresh_attachments())
            self.checks[key] = chk
            row.addWidget(chk)
        row.addStretch(1)
        box_layout.addLayout(row)

        date_row = QHBoxLayout()
        self.date_from = QDateEdit(calendarPopup=True)
        self.date_from.setDisplayFormat("MMM dd, yyyy")
        self.date_from.setDate(QDate.currentDate().addMonths(-1))
        self.date_to = QDateEdit(calendarPopup=True)
        self.date_to.setDisplayFormat("MMM dd, yyyy")
        self.date_to.setDate(QDate.currentDate())
        date_row.addWidget(QLabel("Date From"))
        date_row.addWidget(self.date_from)
        date_row.addSpacing(18)
        date_row.addWidget(QLabel("Date To"))
        date_row.addWidget(self.date_to)
        date_row.addStretch(1)
        box_layout.addLayout(date_row)
        layout.addWidget(box)

        # email
        email_box = QGroupBox("Email")
        form = QFormLayout(email_box)
        form.setSpacing(10)
        self.txt_to = QLineEdit()
        self.txt_to.setPlaceholderText("email1@example.com, email2@example.com")
        self.btn_cc = QPushButton("Add CC")
        self.btn_cc.setProperty("variant", "link")
        self.btn_cc.clicked.connect(self._toggle_cc)
        to_row = QHBoxLayout()
        to_row.addWidget(self.txt_to, 1)
        to_row.addWidget(self.btn_cc)
        form.addRow("To", to_row)
        self.txt_cc = QLineEdit()
        self.txt_cc.setPlaceholderText("cc1@example.com, cc2@example.com")
        self.lbl_cc = QLabel("CC")
        form.addRow(self.lbl_cc, self.txt_cc)
        self.lbl_cc.setVisible(False)
        self.txt_cc.setVisible(False)
        self.txt_subject = QLineEdit()
        form.addRow("Subject", self.txt_subject)
        self.txt_body = QTextEdit()
        self.txt_body.setPlaceholderText("Write your message here...")
        self.txt_body.setMinimumHeight(130)
        form.addRow("Body", self.txt_body)
        layout.addWidget(email_box, 1)

        # attachments (read-only, for transparency)
        att_box = QGroupBox("Attachments")
        att_layout = QVBoxLayout(att_box)
        self.lbl_attachments = QLabel("")
        self.lbl_attachments.setObjectName("hint")
        self.lst_attachments = QListWidget()
        self.lst_attachments.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.lst_attachments.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lst_attachments.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.lst_attachments.setFixedHeight(76)
        att_layout.addWidget(self.lbl_attachments)
        att_layout.addWidget(self.lst_attachments)
        layout.addWidget(att_box)

        # send
        bottom = QHBoxLayout()
        self.txt_send_password = QLineEdit()
        self.txt_send_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_send_password.setPlaceholderText("Password to send")
        self.txt_send_password.setFixedWidth(200)
        self.txt_send_password.returnPressed.connect(self.send_email)
        bottom.addWidget(self.txt_send_password)
        bottom.addStretch(1)
        if self.is_admin:
            self.btn_download = QPushButton("Download Reports")
            self.btn_download.setProperty("variant", "secondary")
            self.btn_download.clicked.connect(self.download_reports)
            bottom.addWidget(self.btn_download)
        self.btn_send = QPushButton("Send Email")
        self.btn_send.clicked.connect(self.send_email)
        bottom.addWidget(self.btn_send)
        layout.addLayout(bottom)
        return page

    # ------------------------------------------------------------------ helpers
    def _on_tab_changed(self, index):
        if self.audit_page is not None and self.tabs.widget(index) is self.audit_page:
            self.audit_page.load()

    def _toggle_cc(self):
        show = not self.txt_cc.isVisible()
        self.lbl_cc.setVisible(show)
        self.txt_cc.setVisible(show)
        self.btn_cc.setText("Hide CC" if show else "Add CC")
        if not show:
            self.txt_cc.clear()

    def _selected_keys(self):
        return [k for k in REPORT_ORDER if k in self.checks and self.checks[k].isChecked()]

    def _date_range(self):
        """(date_from, date_to) as python dates, or None (with a message) when invalid."""
        date_from = self.date_from.date().toPyDate()
        date_to = self.date_to.date().toPyDate()
        if date_from > date_to:
            QMessageBox.warning(self, "Date range", "Date From cannot be after Date To.")
            return None
        return date_from, date_to

    def _refresh_attachments(self, names=None):
        names = names if names is not None else [REPORTS[k].file_name for k in self._selected_keys()]
        self.lst_attachments.clear()
        self.lst_attachments.addItems(names)
        self.lbl_attachments.setText(f"{len(names)} file(s) will be attached")

    def _status(self, message):
        self.lbl_status.setText(message)
        QApplication.processEvents()

    @contextmanager
    def _busy(self, message=""):
        if message:
            self._status(message)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()

    def _confirm(self, title, text):
        answer = QMessageBox.question(
            self, title, text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def _load_saved_fields(self):
        settings = QSettings()
        self.txt_to.setText(settings.value("email/to", ""))
        self.txt_subject.setText(settings.value("email/subject", DEFAULT_SUBJECT))
        cc = settings.value("email/cc", "")
        if cc:
            self._toggle_cc()
            self.txt_cc.setText(cc)

    def _save_fields(self):
        settings = QSettings()
        settings.setValue("email/to", self.txt_to.text().strip())
        settings.setValue("email/cc", self.txt_cc.text().strip())
        settings.setValue("email/subject", self.txt_subject.text().strip())

    def _ask_customers(self, items, index, process_options):
        dlg = CustomerDialog(items, index, process_options, self)
        if dlg.exec() == CustomerDialog.DialogCode.Accepted:
            return dlg.decisions()
        return None

    # ------------------------------------------------------------------ main flow
    def _prepare(self, conn, keys, date_from, date_to):
        """Collect the saved + new records for the date range and make the customer names uniform.
        Returns {key: result} or None."""
        with self._busy("Reading DBF files..."):
            results = collect_new_records(conn, keys, date_from, date_to, progress=self._status)

        for result in results.values():
            if result.warning and not self._confirm("Please confirm", result.warning):
                self._status("Cancelled")
                return None

        self._skipped = [f"{REPORTS[k].label}: no records in this date range"
                         for k, r in results.items() if not r.rows and not r.existing_rows]
        results = {k: r for k, r in results.items() if r.rows or r.existing_rows}
        if not results:
            QMessageBox.information(self, "Nothing to send",
                                    "No records were found for the selected dates.\n\n"
                                    + "\n".join(self._skipped))
            self._status("No records")
            return None

        decisions = resolve_customers(conn, results, self._ask_customers)
        if decisions is None:
            self._status("Cancelled")
            return None
        if decisions:
            audit.log_many(self.user["id"], [
                ("CUSTOMER_SAVED",
                 f"{d['raw']} -> {d['canonical']}" + (f" (process: {d['process']})" if d["process"] else ""))
                for d in decisions])
        return results

    def send_email(self):
        keys = self._selected_keys()
        if not keys:
            QMessageBox.warning(self, "Send", "Select at least one report.")
            return
        if self.txt_send_password.text() != SEND_PASSWORD:
            audit.log("EMAIL_WRONG_PASSWORD", "Incorrect send password", self.user["id"])
            QMessageBox.warning(self, "Send", "Incorrect password.")
            self.txt_send_password.clear()
            return
        to_list, bad = parse_recipients(self.txt_to.text())
        if not to_list or bad:
            QMessageBox.warning(self, "Send", "Enter valid recipient email(s) in To."
                                + (f"\n\nNot valid: {', '.join(bad)}" if bad else ""))
            return
        cc_list, bad_cc = parse_recipients(self.txt_cc.text())
        if bad_cc:
            QMessageBox.warning(self, "Send", f"Not valid CC email(s): {', '.join(bad_cc)}")
            return
        subject = self.txt_subject.text().strip()
        if not subject:
            QMessageBox.warning(self, "Send", "Enter a subject.")
            return
        date_range = self._date_range()
        if date_range is None:
            return
        date_from, date_to = date_range
        try:
            credentials = load_credentials()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Email settings", f"Cannot read email_credentials.txt.\n\n{exc}")
            return

        conn, sent = None, False
        try:
            conn = get_connection()
            results = self._prepare(conn, keys, date_from, date_to)
            if results is None:
                return
            with self._busy("Building files..."):
                attachments = build_attachments(results)
                self._refresh_attachments([name for name, _ in attachments])
                save_records(conn, results)                   # new rows only, not committed yet
            with self._busy("Sending email..."):
                send_report_email(credentials, to_list, cc_list, subject,
                                  self.txt_body.toPlainText(), attachments)
                sent = True
                conn.commit()                                  # only after the email went out
        except Exception as exc:  # noqa: BLE001
            if conn is not None:
                conn.rollback()
            if sent:
                audit.log("EMAIL_SENT_SAVE_FAILED", f"Email sent but records not saved: {exc}",
                          self.user["id"])
                QMessageBox.critical(
                    self, "Saved with a problem",
                    f"The email WAS sent, but the records could not be saved:\n\n{exc}\n\n"
                    "These records will be included again next time.")
            else:
                audit.log("EMAIL_FAILED", str(exc)[:500], self.user["id"])
                QMessageBox.critical(self, "Send failed",
                                     f"The email was not sent and nothing was saved.\n\n{exc}")
            self._status("Failed")
            return
        finally:
            if conn is not None:
                conn.close()

        totals = row_counts(results)
        files = "; ".join(f"{REPORTS[k].file_name} ({totals[k][0]} rows, {totals[k][1]} new)"
                          for k in REPORT_ORDER if k in totals)
        audit.log("EMAIL_SENT",
                  f"Dates: {date_from} to {date_to} | To: {', '.join(to_list)}"
                  + (f" | CC: {', '.join(cc_list)}" if cc_list else "")
                  + f" | Subject: {subject} | Attachments: {files}", self.user["id"])
        self._save_fields()
        self.txt_send_password.clear()
        self._status("Email sent")
        note = ("\n\nNo records: " + "; ".join(self._skipped)) if self._skipped else ""
        QMessageBox.information(
            self, "Email sent",
            f"Email sent to {', '.join(to_list)}.\n\n" +
            "\n".join(f"{REPORTS[k].label}: {totals[k][0]} rows ({totals[k][1]} new)"
                      for k in REPORT_ORDER if k in totals) + note)

    def download_reports(self):
        """Admin only: save the pending reports to a folder to look at them. Nothing is marked as sent."""
        if not self.is_admin:
            return
        keys = self._selected_keys()
        if not keys:
            QMessageBox.warning(self, "Download", "Select at least one report.")
            return
        date_range = self._date_range()
        if date_range is None:
            return
        date_from, date_to = date_range
        folder = QFileDialog.getExistingDirectory(self, "Select folder to save the reports")
        if not folder:
            return
        conn = None
        try:
            conn = get_connection()
            results = self._prepare(conn, keys, date_from, date_to)
            if results is None:
                return
            with self._busy("Saving files..."):
                attachments = build_attachments(results)
                for name, data in attachments:
                    with open(os.path.join(folder, name), "wb") as f:
                        f.write(data)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Download failed", str(exc))
            self._status("Failed")
            return
        finally:
            if conn is not None:
                conn.close()          # nothing was inserted
        names = ", ".join(name for name, _ in attachments)
        audit.log("REPORT_DOWNLOADED", f"Dates: {date_from} to {date_to} | {names} -> {folder}",
                  self.user["id"])
        self._refresh_attachments([name for name, _ in attachments])
        self._status("Reports saved")
        QMessageBox.information(self, "Download",
                                f"Saved {len(attachments)} file(s) to:\n{folder}\n\n"
                                "New records are not saved to the database by a download.")
        if hasattr(os, "startfile"):
            os.startfile(folder)  # noqa: S606 (Windows only)
