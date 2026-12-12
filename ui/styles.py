"""One global teal stylesheet for the whole application."""
from db.config import ICON_PNG

TEAL = "#0F766E"
TEAL_DARK = "#115E59"
TEAL_DEEP = "#134E4A"
TEAL_LIGHT = "#F0FDFA"
TEAL_SOFT = "#CCFBF1"

APP_STYLE = f"""
QWidget {{
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
    color: #0F172A;
}}
QMainWindow, QDialog {{ background: #F1F5F9; }}

#banner {{ background: {TEAL}; border-radius: 10px; }}
#banner QLabel {{ color: white; background: transparent; }}
#bannerTitle {{ font-size: 15pt; font-weight: 700; }}
#bannerSub {{ font-size: 9pt; color: {TEAL_SOFT}; }}
#dialogTitle {{ font-size: 13pt; font-weight: 700; color: {TEAL}; }}
#hint {{ color: #475569; }}
#status {{ color: {TEAL_DEEP}; padding: 2px 4px; }}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDateEdit {{
    background: white;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: {TEAL};
    selection-color: white;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus {{
    border: 1px solid {TEAL};
}}
QLineEdit:disabled, QComboBox:disabled {{ background: #E2E8F0; color: #64748B; }}

/* read-only text the user can select and copy */
QLineEdit#copyField {{ background: transparent; border: none; border-radius: 0; padding: 6px 8px; }}
QLineEdit#copyField:focus {{ background: {TEAL_SOFT}; border: none; }}

/* customer already saved in the database (still editable) */
QComboBox[known="true"] {{ background: #D5F5EE; border: 1px solid #8FD3C6; }}

QPushButton {{
    background: {TEAL};
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 18px;
    font-weight: 600;
}}
QPushButton:hover {{ background: {TEAL_DARK}; }}
QPushButton:pressed {{ background: {TEAL_DEEP}; }}
QPushButton:disabled {{ background: #94A3B8; color: #E2E8F0; }}
QPushButton[variant="secondary"] {{
    background: white;
    color: {TEAL};
    border: 1px solid {TEAL};
}}
QPushButton[variant="secondary"]:hover {{ background: {TEAL_LIGHT}; }}
QPushButton[variant="link"] {{
    background: transparent;
    color: {TEAL};
    padding: 4px 8px;
    font-weight: 600;
}}
QPushButton[variant="link"]:hover {{ color: {TEAL_DEEP}; text-decoration: underline; }}

QGroupBox {{
    background: white;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    margin-top: 16px;
    padding: 16px 12px 12px 12px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: {TEAL};
}}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid #94A3B8; border-radius: 4px; background: white;
}}
QCheckBox::indicator:checked {{ background: {TEAL}; border: 1px solid {TEAL}; }}
QCheckBox::indicator:disabled {{ background: #CBD5E1; }}
QCheckBox::indicator:checked:disabled {{ background: #5EADA5; border: 1px solid #5EADA5; }}

QTableWidget, QTableView, QListWidget {{
    background: white;
    alternate-background-color: {TEAL_LIGHT};
    gridline-color: #E2E8F0;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    selection-background-color: {TEAL_SOFT};
    selection-color: {TEAL_DEEP};
}}
QHeaderView::section {{
    background: {TEAL};
    color: white;
    padding: 8px;
    border: none;
    border-right: 1px solid {TEAL_DARK};
    font-weight: 600;
}}

QTabWidget::pane {{
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    background: #F1F5F9;
    top: -1px;
}}
QTabBar::tab {{
    background: #E2E8F0;
    color: #334155;
    padding: 9px 24px;
    margin-right: 3px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}}
QTabBar::tab:selected {{ background: {TEAL}; color: white; }}
QTabBar::tab:hover:!selected {{ background: {TEAL_SOFT}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #94A3B8; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def build_style():
    """APP_STYLE plus a white check mark for the teal checkboxes (drawn once into a temp PNG)."""
    import os
    import tempfile

    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap

    path = os.path.join(tempfile.gettempdir(), "mrs_check.png")
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("white"), 2.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPolyline([QPointF(3.8, 8.4), QPointF(6.9, 11.6), QPointF(12.4, 4.8)])
    painter.end()
    pixmap.save(path, "PNG")
    url = path.replace("\\", "/")

    # small chevron for combo boxes / date boxes (so their drop-down has no dark edge)
    arrow_path = os.path.join(tempfile.gettempdir(), "mrs_arrow.png")
    arrow = QPixmap(12, 12)
    arrow.fill(Qt.GlobalColor.transparent)
    painter = QPainter(arrow)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#475569"), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPolyline([QPointF(2.5, 4.3), QPointF(6.0, 7.8), QPointF(9.5, 4.3)])
    painter.end()
    arrow.save(arrow_path, "PNG")
    arrow_url = arrow_path.replace("\\", "/")

    return APP_STYLE + f"""
QCheckBox::indicator:checked {{ image: url("{url}"); }}
QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 26px;
    border: none;
    border-left: 1px solid #E2E8F0;
}}
QComboBox::down-arrow, QDateEdit::down-arrow {{
    image: url("{arrow_url}");
    width: 12px;
    height: 12px;
}}
"""


def logo_label(size=44):
    """The app icon on a small white badge, for the teal banners."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QLabel

    label = QLabel()
    pixmap = QPixmap(ICON_PNG)
    if not pixmap.isNull():
        label.setPixmap(pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
    label.setFixedSize(size + 10, size + 10)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("background: white; border-radius: 14px;")
    return label
