import os
from contextlib import contextmanager

from PyQt6.QtCore import QDate, QSettings, Qt
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QFileDialog,
                             QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QMainWindow, QMessageBox, QPushButton, QTabWidget,
                             QTextEdit, QVBoxLayout, QWidget)

from db.config import DEFAULT_SUBJECT, DEPARTMENT_REPORTS, SEND_PASSWORD
from db.database import get_connection
from reports import REPORT_ORDER, REPORTS
from services import audit
from services.workflow import (build_attachments, collect_new_records, lock_and_find_conflicts,
                               resolve_customers, row_counts, save_records)
from ui.audit_page import AuditPage
from ui.customer_dialog import CustomerDialog
from ui.styles import logo_label
from ui.widgets import NoWheelDateEdit
from utils.emailer import load_credentials, parse_recipients, send_report_email


class MainWindow(QMainWindow):
    def __init__(self, user):
        super().__init__()
        self.user = user
        self.is_admin = user["department"] == "Admin"
        self.allowed = DEPARTMENT_REPORTS.get(user["department"], [])
        self._skipped = []
        self._generated = None      # files + records ready to send (set by Generate)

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
        self._invalidate()

    # ------------------------------------------------------------------ layout
    def _build_banner(self):
        banner = QFrame()
        banner.setObjectName("banner")
        row = QHBoxLayout(banner)
        row.setContentsMargins(18, 12, 18, 12)
        row.setSpacing(14)
        row.addWidget(logo_label(40))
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
            chk.toggled.connect(lambda _checked: self._invalidate())
            self.checks[key] = chk
            row.addWidget(chk)
        row.addStretch(1)
        box_layout.addLayout(row)

        date_row = QHBoxLayout()
        self.date_from = NoWheelDateEdit(calendarPopup=True)
        self.date_from.setDisplayFormat("MMM dd, yyyy")
        self.date_from.setDate(QDate.currentDate().addMonths(-1))
        self.date_to = NoWheelDateEdit(calendarPopup=True)
        self.date_to.setDisplayFormat("MMM dd, yyyy")
        self.date_to.setDate(QDate.currentDate())
        self.date_from.dateChanged.connect(lambda _d: self._invalidate())
        self.date_to.dateChanged.connect(lambda _d: self._invalidate())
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
        self.btn_download = None
        if self.is_admin:
            self.btn_download = QPushButton("Download Reports")
            self.btn_download.setProperty("variant", "secondary")
            self.btn_download.clicked.connect(self.download_reports)
            bottom.addWidget(self.btn_download)
        self.btn_generate = QPushButton("Generate")
        self.btn_generate.clicked.connect(self.generate)
        bottom.addWidget(self.btn_generate)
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

    def _show_attachments(self, entries):
        self.lst_attachments.clear()
        self.lst_attachments.addItems(entries)
        if entries:
            self.lbl_attachments.setText(f"{len(entries)} file(s) ready to attach")
        else:
            self.lbl_attachments.setText("Nothing generated yet. Click Generate to prepare the files.")

    def _invalidate(self, message=None):
        """Forget the generated files (settings changed, email sent, ...). Email fields are kept."""
        had_files = self._generated is not None
        self._generated = None
        self._show_attachments([])
        self._update_buttons()
        if message:
            self._status(message)
        elif had_files:
            self._status("Settings changed - click Generate again.")

    def _update_buttons(self):
        ready = self._generated is not None
        self.btn_send.setEnabled(ready)
        if self.btn_download is not None:
            self.btn_download.setEnabled(ready)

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

    def generate(self):
        """Read the DBF files, merge with the saved records, confirm customers, build the files."""
        keys = self._selected_keys()
        if not keys:
            QMessageBox.warning(self, "Generate", "Select at least one report.")
            return
        date_range = self._date_range()
        if date_range is None:
            return
        date_from, date_to = date_range

        self._invalidate()
        conn = None
        try:
            conn = get_connection()
            results = self._prepare(conn, keys, date_from, date_to)
            if results is None:
                return
            with self._busy("Building files..."):
                attachments = build_attachments(results)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Generate failed", str(exc))
            self._status("Failed")
            return
        finally:
            if conn is not None:
                conn.close()          # nothing was inserted

        totals = row_counts(results)
        entries = [f"{REPORTS[k].file_name}   -   {totals[k][0]} rows ({totals[k][1]} new)"
                   for k in REPORT_ORDER if k in totals]
        self._generated = {
            "results": results, "attachments": attachments, "totals": totals,
            "date_from": date_from, "date_to": date_to, "skipped": list(self._skipped),
        }
        self._show_attachments(entries)
        self._update_buttons()
        audit.log("REPORT_GENERATED",
                  f"Dates: {date_from} to {date_to} | " + "; ".join(entries), self.user["id"])
        self._status("Files generated - finish the email, then click Send Email")

    def send_email(self):
        if self._generated is None:
            QMessageBox.warning(self, "Send", "Click Generate first.")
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
        try:
            credentials = load_credentials()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Email settings", f"Cannot read email_credentials.txt.\n\n{exc}")
            return

        gen = self._generated
        results, attachments, totals = gen["results"], gen["attachments"], gen["totals"]
        date_from, date_to = gen["date_from"], gen["date_to"]

        conn, sent = None, False
        try:
            conn = get_connection()
            with self._busy("Checking the records..."):
                conflicts = lock_and_find_conflicts(conn, results)
            if conflicts:
                conn.rollback()
                detail = "\n".join(f"{REPORTS[k].label}: {len(v)} record(s)" for k, v in conflicts.items())
                audit.log("EMAIL_BLOCKED", "Records already saved by someone else: " + detail.replace("\n", "; "),
                          self.user["id"])
                QMessageBox.warning(
                    self, "Records already saved",
                    "Some of these records were saved by someone else after you clicked Generate:\n\n"
                    f"{detail}\n\nNothing was sent. Please click Generate again. "
                    "Your email message is kept.")
                self._invalidate("Click Generate again")
                return
            with self._busy("Sending email..."):
                save_records(conn, results)                   # new rows only, not committed yet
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
                    "These records will be included again next time. Click Generate before sending again.")
                self._invalidate("Email sent, records not saved")
            else:
                audit.log("EMAIL_FAILED", str(exc)[:500], self.user["id"])
                QMessageBox.critical(
                    self, "Send failed",
                    f"The email was not sent and nothing was saved.\n\n{exc}\n\n"
                    "Your message and files are still here - fix the problem and click Send Email again.")
                self._status("Send failed - nothing was saved")
            return
        finally:
            if conn is not None:
                conn.close()

        files = "; ".join(f"{REPORTS[k].file_name} ({totals[k][0]} rows, {totals[k][1]} new)"
                          for k in REPORT_ORDER if k in totals)
        audit.log("EMAIL_SENT",
                  f"Dates: {date_from} to {date_to} | To: {', '.join(to_list)}"
                  + (f" | CC: {', '.join(cc_list)}" if cc_list else "")
                  + f" | Subject: {subject} | Attachments: {files}", self.user["id"])
        self._save_fields()
        self.txt_send_password.clear()
        self._invalidate("Email sent")
        note = ("\n\nNo records: " + "; ".join(gen["skipped"])) if gen["skipped"] else ""
        QMessageBox.information(
            self, "Email sent",
            f"Email sent to {', '.join(to_list)}.\n\n" +
            "\n".join(f"{REPORTS[k].label}: {totals[k][0]} rows ({totals[k][1]} new)"
                      for k in REPORT_ORDER if k in totals) + note)

    def download_reports(self):
        """Admin only: save the generated files to a folder. Nothing is saved to the database."""
        if not self.is_admin:
            return
        if self._generated is None:
            QMessageBox.warning(self, "Download", "Click Generate first.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Select folder to save the reports")
        if not folder:
            return
        gen = self._generated
        try:
            with self._busy("Saving files..."):
                for name, data in gen["attachments"]:
                    with open(os.path.join(folder, name), "wb") as f:
                        f.write(data)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Download failed", str(exc))
            self._status("Failed")
            return
        names = ", ".join(name for name, _ in gen["attachments"])
        audit.log("REPORT_DOWNLOADED",
                  f"Dates: {gen['date_from']} to {gen['date_to']} | {names} -> {folder}", self.user["id"])
        self._status("Reports saved")
        QMessageBox.information(self, "Download",
                                f"Saved {len(gen['attachments'])} file(s) to:\n{folder}\n\n"
                                "Nothing was saved to the database. Records are only saved when the email is sent.")
        if hasattr(os, "startfile"):
            os.startfile(folder)  # noqa: S606 (Windows only)
