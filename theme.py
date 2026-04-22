from __future__ import annotations

from PySide6.QtCore import QObject, QEvent
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QTableWidget, QTableView, QHeaderView,
    QComboBox, QDateEdit, QAbstractItemView, QMenu,
    QMessageBox, QDialog, QWidget, QListView, QCalendarWidget
)


STYLE_SHEET = r"""
/* ===== Global light modern theme ===== */
QWidget { font-family: "Segoe UI", "Cairo"; font-size: 10.5pt; }

QMessageBox, QDialog { background: #FFFFFF; color: #0F172A; }
QMessageBox QLabel, QDialog QLabel { color: #0F172A; }
QMessageBox QPushButton { min-width: 90px; padding: 6px 12px; }

QFrame { border: none; }
QScrollArea { border: none; background: transparent; }

QPushButton {
  padding: 6px 12px;
  border-radius: 10px;
  border: 1px solid #CBD5E1;
  background: #FFFFFF;
}
QPushButton:hover { background: #F1F5F9; }
QPushButton:pressed { background: #E2E8F0; }

QLineEdit, QComboBox, QDateEdit, QSpinBox {
  padding: 6px 8px;
  border-radius: 10px;
  border: 1px solid #CBD5E1;
  background: #FFFFFF;
}

QGroupBox { border: none; border-radius: 12px; margin-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #0F172A; }


/* ===== Tabs modern shell ===== */
QTabWidget::pane {
  border: 1px solid #E2E8F0;
  border-radius: 16px;
  background: #FFFFFF;
  top: -1px;
}

QTabBar::tab {
  background: #F8FAFC;
  color: #475569;
  border: 1px solid #E2E8F0;
  border-bottom: none;
  padding: 10px 18px;
  margin-left: 6px;
  min-width: 120px;
  border-top-left-radius: 14px;
  border-top-right-radius: 14px;
  font-weight: 700;
}

QTabBar::tab:selected {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                              stop:0 #6366F1, stop:1 #8B5CF6);
  color: #FFFFFF;
  border-color: #6366F1;
}

QTabBar::tab:hover:!selected {
  background: #EEF2FF;
  color: #4338CA;
}

QTabBar::tab:disabled {
  background: #F1F5F9;
  color: #94A3B8;
}

/* ===== Tables ===== */
QTableWidget, QTableView {
  gridline-color: #E5EAF1;
  border: 1px solid #E2E8F0;
  border-radius: 12px;
  background: #FFFFFF;
  alternate-background-color: #F8FBFF;
  selection-background-color: #DBEAFE;
  selection-color: #0F172A;
}

QHeaderView::section {
  background: #2F5597;
  color: white;
  font-weight: 700;
  padding: 6px 8px;
  border: 1px solid #2A4A83;
}

QTableCornerButton::section { background: #2F5597; border: 1px solid #2A4A83; }

/* ===== Force all popups / menus / calendars light ===== */
QComboBox QAbstractItemView,
QDateEdit QAbstractItemView,
QListView {
  background: #ffffff;
  color: #0f172a;
  border: 1px solid #d9e2ec;
  selection-background-color: #dbeafe;
  selection-color: #0f172a;
  outline: none;
}

QComboBox QAbstractItemView::item,
QDateEdit QAbstractItemView::item,
QListView::item {
  background: #ffffff;
  color: #0f172a;
  min-height: 24px;
  padding: 4px 8px;
}

QComboBox QAbstractItemView::item:selected,
QDateEdit QAbstractItemView::item:selected,
QListView::item:selected {
  background: #dbeafe;
  color: #0f172a;
}

QMenu, QToolTip, QMessageBox, QMessageBox QWidget {
  background: #ffffff;
  color: #0f172a;
  border: 1px solid #dbe7ee;
}
QMenu::item {
  background: transparent;
  color: #0f172a;
  padding: 8px 12px;
  margin: 2px 4px;
  border-radius: 8px;
}
QMenu::item:selected {
  background: #e8f1ff;
  color: #1d4ed8;
}
QCalendarWidget QWidget,
QCalendarWidget QTableView,
QCalendarWidget QMenu {
  background: #ffffff;
  color: #0f172a;
}
"""


_POPUP_LIGHT_QSS = """
QAbstractItemView {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #d9e2ec;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    outline: none;
}
QAbstractItemView::item {
    background-color: #ffffff;
    color: #0f172a;
    min-height: 24px;
    padding: 4px 8px;
}
QAbstractItemView::item:selected {
    background-color: #dbeafe;
    color: #0f172a;
}
QMenu {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #dbe7ee;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    background: transparent;
    color: #0f172a;
    padding: 8px 12px;
    border-radius: 8px;
    margin: 2px 4px;
}
QMenu::item:selected {
    background-color: #e8f1ff;
    color: #1d4ed8;
}
QCalendarWidget QWidget, QCalendarWidget QAbstractItemView, QCalendarWidget QTableView, QCalendarWidget QMenu {
    background-color: #ffffff;
    color: #0f172a;
}
QMessageBox, QDialog {
    background-color: #ffffff;
    color: #0f172a;
}
QMessageBox QLabel, QDialog QLabel {
    color: #0f172a;
    background: transparent;
}
"""


def _append_stylesheet(widget, css: str):
    try:
        base = widget.styleSheet() or ""
        if css not in base:
            widget.setStyleSheet((base + "\n" + css).strip())
    except Exception:
        pass


def _apply_light_palette(widget):
    try:
        pal = widget.palette()
        pal.setColor(QPalette.Window, QColor("#ffffff"))
        pal.setColor(QPalette.Base, QColor("#ffffff"))
        pal.setColor(QPalette.Text, QColor("#0f172a"))
        pal.setColor(QPalette.WindowText, QColor("#0f172a"))
        pal.setColor(QPalette.ButtonText, QColor("#0f172a"))
        pal.setColor(QPalette.Highlight, QColor("#dbeafe"))
        pal.setColor(QPalette.HighlightedText, QColor("#0f172a"))
        widget.setPalette(pal)
    except Exception:
        pass


def _apply_light_popup(widget):
    try:
        if widget is None:
            return
        _append_stylesheet(widget, _POPUP_LIGHT_QSS)
        _apply_light_palette(widget)
        try:
            widget.setAutoFillBackground(True)
        except Exception:
            pass
        try:
            widget.ensurePolished()
            widget.update()
        except Exception:
            pass
    except Exception:
        pass


def _apply_combo_family_light(combo):
    try:
        if combo is None:
            return
        _apply_light_popup(combo)
        view = None
        try:
            view = combo.view()
        except Exception:
            view = None
        if view is not None:
            _apply_light_popup(view)
            try:
                _apply_light_popup(view.window())
            except Exception:
                pass
    except Exception:
        pass


class ThemeHelper(QObject):
    """Apply safe light polish automatically to tables, popups, menus and dialogs."""

    def eventFilter(self, obj, event):
        try:
            et = event.type()
            if et in (QEvent.Show, QEvent.Polish, QEvent.PolishRequest):
                if isinstance(obj, (QTableWidget, QTableView)):
                    self._apply_table(obj)
                elif isinstance(obj, (QComboBox, QDateEdit)):
                    _apply_combo_family_light(obj)
                elif isinstance(obj, (QAbstractItemView, QListView, QMenu, QMessageBox, QDialog, QCalendarWidget)):
                    _apply_light_popup(obj)
                    if isinstance(obj, QCalendarWidget):
                        try:
                            _apply_light_popup(obj.findChild(QTableView))
                        except Exception:
                            pass
        except Exception:
            pass
        return super().eventFilter(obj, event)

    @staticmethod
    def _apply_table(table):
        if hasattr(table, "setAlternatingRowColors"):
            table.setAlternatingRowColors(True)
        try:
            hdr = table.horizontalHeader()
            hdr.setStretchLastSection(True)
            hdr.setDefaultAlignment(hdr.defaultAlignment())
        except Exception:
            pass


def color_for_key(key: str) -> QColor:
    """Deterministic pleasant color for charts (different for different keys)."""
    key = (key or "").strip()
    if not key:
        return QColor("#60A5FA")
    h = 0
    for ch in key:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    hue = h % 360
    return QColor.fromHsl(hue, 160, 150)
