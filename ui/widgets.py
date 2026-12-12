"""Small widgets shared by the screens."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QAbstractScrollArea, QApplication, QComboBox, QDateEdit, QLineEdit


def _pass_wheel_to_list(widget, event):
    """Hand the mouse wheel to the table/list that contains the widget (so it scrolls),
    instead of letting the widget change its own value."""
    area = widget.parentWidget()
    while area is not None and not isinstance(area, QAbstractScrollArea):
        area = area.parentWidget()
    if area is None:
        event.ignore()
        return
    QApplication.sendEvent(area.viewport(), event)
    event.accept()


class NoWheelComboBox(QComboBox):
    """A drop-down that ignores the mouse wheel, so scrolling a list never changes it by accident."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        _pass_wheel_to_list(self, event)


class NoWheelDateEdit(QDateEdit):
    """A date box that ignores the mouse wheel (same reason as above)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        _pass_wheel_to_list(self, event)


class CopyField(QLineEdit):
    """Read-only text that looks like a label but can be selected and copied.
    Click it to select everything, then press Ctrl+C (right-click also offers Copy)."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setObjectName("copyField")
        self.setReadOnly(True)
        self.setCursorPosition(0)
        self.setToolTip(text)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self._select_everything)

    def _select_everything(self):
        # select backwards so the view stays at the start of the name
        self.setSelection(len(self.text()), -len(self.text()))
