from PyQt6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QVBoxLayout)

from services.auth import AuthError, UsernameTakenError, register_user


class SignupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.username = ""
        self.setWindowTitle("Create an account")
        self.setFixedWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Create an account")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)
        hint = QLabel("After signing up, IT must assign your department before you can log in.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(10)
        self.txt_name = QLineEdit()
        self.txt_user = QLineEdit()
        self.txt_pass = QLineEdit()
        self.txt_confirm = QLineEdit()
        for box in (self.txt_pass, self.txt_confirm):
            box.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Name", self.txt_name)
        form.addRow("Username", self.txt_user)
        form.addRow("Password", self.txt_pass)
        form.addRow("Confirm password", self.txt_confirm)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setProperty("variant", "secondary")
        btn_cancel.clicked.connect(self.reject)
        self.btn_create = QPushButton("Sign Up")
        self.btn_create.setDefault(True)
        self.btn_create.clicked.connect(self.do_signup)
        row.addWidget(btn_cancel)
        row.addWidget(self.btn_create)
        layout.addLayout(row)

    def do_signup(self):
        if self.txt_pass.text() != self.txt_confirm.text():
            QMessageBox.warning(self, "Sign up", "The passwords do not match.")
            return
        try:
            register_user(self.txt_user.text(), self.txt_pass.text(), self.txt_name.text())
        except (AuthError, UsernameTakenError) as exc:
            QMessageBox.warning(self, "Sign up", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Database error", f"Cannot create the account.\n\n{exc}")
            return
        self.username = self.txt_user.text().strip()
        QMessageBox.information(
            self, "Account created",
            "Your account was created.\nAsk IT to assign your department, then log in.")
        self.accept()
