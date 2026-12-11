from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QVBoxLayout)

from services.auth import AuthError, authenticate
from ui.signup_dialog import SignupDialog
from ui.styles import logo_label


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.user = None
        self.setWindowTitle("Monthly Report Sender - Login")
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(14)

        banner = QFrame()
        banner.setObjectName("banner")
        b = QHBoxLayout(banner)
        b.setContentsMargins(18, 14, 18, 14)
        b.setSpacing(14)
        b.addWidget(logo_label(48))
        texts = QVBoxLayout()
        title = QLabel("Monthly Report Sender")
        title.setObjectName("bannerTitle")
        sub = QLabel("Masterbatch Philippines, Inc.")
        sub.setObjectName("bannerSub")
        texts.addWidget(title)
        texts.addWidget(sub)
        b.addLayout(texts)
        b.addStretch(1)
        layout.addWidget(banner)

        form = QFormLayout()
        form.setSpacing(10)
        self.txt_user = QLineEdit()
        self.txt_user.setPlaceholderText("Username")
        self.txt_pass = QLineEdit()
        self.txt_pass.setPlaceholderText("Password")
        self.txt_pass.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Username", self.txt_user)
        form.addRow("Password", self.txt_pass)
        layout.addLayout(form)

        self.btn_login = QPushButton("Log In")
        self.btn_login.setDefault(True)
        self.btn_login.clicked.connect(self.do_login)
        layout.addWidget(self.btn_login)

        self.btn_signup = QPushButton("Create an account")
        self.btn_signup.setProperty("variant", "link")
        self.btn_signup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_signup.clicked.connect(self.open_signup)
        layout.addWidget(self.btn_signup, alignment=Qt.AlignmentFlag.AlignCenter)

        self.txt_pass.returnPressed.connect(self.do_login)
        self.txt_user.returnPressed.connect(self.txt_pass.setFocus)

    def do_login(self):
        try:
            self.user = authenticate(self.txt_user.text(), self.txt_pass.text())
        except AuthError as exc:
            QMessageBox.warning(self, "Login", str(exc))
            self.txt_pass.clear()
            self.txt_pass.setFocus()
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Database error", f"Cannot reach the database.\n\n{exc}")
            return
        self.accept()

    def open_signup(self):
        dlg = SignupDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.txt_user.setText(dlg.username)
            self.txt_pass.clear()
            self.txt_pass.setFocus()
