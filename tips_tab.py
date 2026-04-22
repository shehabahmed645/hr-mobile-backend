# -*- coding: utf-8 -*-
"""Tips / تبس module.

This file is designed to be resilient across schema variants in existing user DBs.
"""
from __future__ import annotations

import os
import datetime as _dt
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QStringListModel, QPoint, QRect
from PySide6.QtGui import QFont, QPainter, QColor, QPen, QPolygon
from PySide6.QtCharts import QChart, QChartView, QPieSeries
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QPushButton, QTableWidget, QTableWidgetItem,
    QSpinBox, QComboBox, QCheckBox, QMessageBox, QDialog, QLineEdit, QCompleter, QFileDialog,
    QFrame, QGridLayout, QHeaderView, QAbstractItemView, QSizePolicy
)
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from openpyxl import Workbook, load_workbook
from export_engine import export_table_to_excel as unified_export_table_to_excel, print_widget as unified_print_widget

try:
    from services import normalize_branch_name, get_master_branches
except Exception:
    def normalize_branch_name(name):
        return str(name or '').strip()
    def get_master_branches(_session_factory):
        return []

try:
    from sqlalchemy import text as sa_text
except Exception:
    sa_text = None


def _safe_db_path() -> str:
    """Return the active DB path used by the app.

    We rely on db.resolve_db_path() when available to keep a single DB across extracted versions.
    """
    try:
        from db import resolve_db_path
        return resolve_db_path("hr.db")
    except Exception:
        return str(Path.cwd() / "hr.db")


def _ensure_tips_month_lock_table() -> None:
    """Create a small lock table (doesn't modify existing tables/data)."""
    try:
        con = sqlite3.connect(_safe_db_path())
        cur = con.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tips_month_lock (
              branch TEXT NOT NULL,
              year   INTEGER NOT NULL,
              month  INTEGER NOT NULL,
              locked INTEGER NOT NULL DEFAULT 0,
              closed_at TEXT,
              closed_by TEXT,
              PRIMARY KEY (branch, year, month)
            )
            """
        )
        con.commit()
        con.close()
    except Exception:
        pass



def _tips_has_perm(widget, perm: str) -> bool:
    try:
        p = widget
        for _ in range(8):
            if p is None:
                break
            perms = getattr(p, "perms", None)
            if isinstance(perms, set):
                return perm in perms
            p = p.parentWidget() if hasattr(p, "parentWidget") else None
    except Exception:
        pass
    return True


def _tips_apply_permission_guards(widget) -> None:
    try:
        can_view = _tips_has_perm(widget, "tips.view")
        can_edit = _tips_has_perm(widget, "tips.edit")
        can_export = _tips_has_perm(widget, "tips.export")
        can_analytics = _tips_has_perm(widget, "tips.analytics")
    except Exception:
        can_view = can_edit = can_export = can_analytics = True

    try:
        if hasattr(widget, "btn_export_excel"):
            widget.btn_export_excel.setVisible(can_export)
            widget.btn_export_excel.setEnabled(can_export)
        if hasattr(widget, "btn_export_pdf"):
            widget.btn_export_pdf.setVisible(can_export)
            widget.btn_export_pdf.setEnabled(can_export)
    except Exception:
        pass

    try:
        for attr in ("btn_save", "btn_add", "btn_delete", "btn_update", "btn_lock", "btn_unlock",
                     "btn_lock_branch", "btn_unlock_branch", "btn_lock_all", "btn_unlock_all"):
            if hasattr(widget, attr):
                obj = getattr(widget, attr)
                obj.setVisible(can_edit)
                obj.setEnabled(can_edit)
    except Exception:
        pass

    try:
        for attr in ("btn_analytics", "btn_open_analytics", "btn_show_analytics"):
            if hasattr(widget, attr):
                obj = getattr(widget, attr)
                obj.setVisible(can_analytics)
                obj.setEnabled(can_analytics)
    except Exception:
        pass

def apply_tips_styles(widget: QWidget) -> None:
    widget.setStyleSheet("""
        QWidget { background: #f8fafc; color: #0f172a; font-size: 12px; }
        QDialog { background: #f8fafc; }
        QTabWidget::pane { border: 1px solid #dbe3ee; background: #f8fafc; }
        QTabBar::tab { background: #ffffff; color: #0f172a; border: 1px solid #dbe3ee; padding: 7px 12px; }
        QTabBar::tab:selected { background: #eef4ff; border-color: #2f5da8; font-weight: 700; }
        QTableWidget { background: #ffffff; color: #0f172a; gridline-color: #d0d7de; border: 1px solid #dbe3ee; }
        QHeaderView::section { background: #2f5da8; color: white; padding: 6px; border: none; }
        QPushButton { background: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; }
        QPushButton:hover { background: #eef4ff; border-color: #93c5fd; }
        QPushButton:pressed { background: #dbeafe; }
        QLineEdit, QComboBox, QSpinBox { background: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px; }
        QFrame[card='true'] { background: #ffffff; border: 1px solid #dbe3ee; border-radius: 14px; }
    """)


def _msg(parent, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


class Simple3DBarChart(QWidget):
    """Pseudo 3D bar chart (no external deps)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = []  # list[(label, value)]
        self._title = ""
        self.setMinimumHeight(240)

    def set_title(self, title: str):
        self._title = title or ""
        self.update()

    def set_data(self, data):
        try:
            self._data = [(str(a), float(b)) for a, b in (data or [])]
        except Exception:
            self._data = []
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect().adjusted(12, 12, -12, -12)

        # title
        if self._title:
            f = QFont("Arial", 11)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#111827"))
            p.drawText(r.adjusted(0, 0, 0, -r.height() + 24), Qt.AlignLeft | Qt.AlignVCenter, self._title)
            r = r.adjusted(0, 28, 0, 0)

        if not self._data:
            p.setFont(QFont("Arial", 10))
            p.setPen(QColor("#6b7280"))
            p.drawText(r, Qt.AlignCenter, "لا توجد بيانات")
            return

        values = [v for _, v in self._data]
        vmax = max(values) if max(values) > 0 else 1.0

        chart_r = r.adjusted(0, 0, 0, -28)
        base_y = chart_r.bottom()
        n = len(self._data)
        gap = 10
        bar_w = max(18, int((chart_r.width() - gap * (n - 1)) / max(1, n)))
        bar_w = min(bar_w, 80)
        total_w = n * bar_w + (n - 1) * gap
        x0 = chart_r.left() + max(0, int((chart_r.width() - total_w) / 2))
        depth = 10
        height_max = chart_r.height() - 10

        p.setPen(QPen(QColor("#d1d5db")))
        p.drawLine(chart_r.left(), base_y, chart_r.right(), base_y)

        for i, (lab, val) in enumerate(self._data):
            h = int((val / vmax) * height_max)
            x = x0 + i * (bar_w + gap)
            y = base_y - h

            # front
            p.setBrush(QColor(70, 160, 240))
            p.setPen(QPen(QColor(40, 120, 200)))
            p.drawRect(x, y, bar_w, h)

            # top
            top = QPolygon([
                QPoint(x, y),
                QPoint(x + depth, y - depth),
                QPoint(x + bar_w + depth, y - depth),
                QPoint(x + bar_w, y),
            ])
            p.setBrush(QColor(110, 190, 255))
            p.drawPolygon(top)

            # side
            side = QPolygon([
                QPoint(x + bar_w, y),
                QPoint(x + bar_w + depth, y - depth),
                QPoint(x + bar_w + depth, y - depth + h),
                QPoint(x + bar_w, y + h),
            ])
            p.setBrush(QColor(45, 135, 215))
            p.drawPolygon(side)

            # value
            p.setPen(QColor("#111827"))
            p.setFont(QFont("Arial", 9))
            p.drawText(QRect(x, y - 18, bar_w + depth, 16), Qt.AlignCenter, f"{val:.0f}")

            # label
            p.setPen(QColor("#374151"))
            p.drawText(QRect(x, chart_r.bottom() + 2, bar_w + depth, 24), Qt.AlignCenter, lab)


class TipsAnalyticsDialog(QDialog):
    def __init__(self, snapshot: dict, parent=None):
        super().__init__(parent)
        self.snapshot = snapshot or {}
        self.setWindowTitle("تحليل ورسومات التبس")
        self.resize(1180, 760)
        apply_tips_styles(self)

        self.chart_views = []
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("تحليل ورسومات التبس")
        title.setStyleSheet("font-size:24px;font-weight:800;color:#0f172a;")
        subtitle = QLabel("يعرض ملخص التبس مع الرسومات والملخصات بدون تغيير المنطق")
        subtitle.setStyleSheet("color:#64748b;font-size:12px;")
        hwrap = QVBoxLayout()
        hwrap.addWidget(title)
        hwrap.addWidget(subtitle)
        head.addLayout(hwrap)
        head.addStretch(1)
        self.btn_export_excel = QPushButton("شامل Excel تصدير")
        self.btn_export_pdf = QPushButton("شامل PDF تصدير")
        self.btn_close = QPushButton("إغلاق")
        self.btn_export_excel.clicked.connect(self.export_excel)
        self.btn_export_pdf.clicked.connect(self.export_pdf)
        self.btn_close.clicked.connect(self.accept)
        head.addWidget(self.btn_export_excel)
        head.addWidget(self.btn_export_pdf)
        head.addWidget(self.btn_close)
        root.addLayout(head)
        try:
            self.btn_export_excel.setVisible(_tips_has_perm(self, "tips.export"))
            self.btn_export_pdf.setVisible(_tips_has_perm(self, "tips.export"))
        except Exception:
            pass

        scope = self.snapshot.get("scope_text", "-")
        self.lbl_scope = QLabel(f"النطاق الحالي: {scope}")
        self.lbl_scope.setStyleSheet("background:#ffffff;border:1px solid #dbe3ee;border-radius:12px;padding:10px 12px;font-weight:700;color:#0f766e;")
        root.addWidget(self.lbl_scope)

        kpis = QGridLayout()
        self.kpi_labels = {}
        for idx, (key, title_txt, color) in enumerate([
            ("total_budget", "إجمالي التبس", "#eef4ff"),
            ("total_paid", "إجمالي التوزيع", "#ede9fe"),
            ("best_branch", "أفضل فرع", "#dcfce7"),
            ("best_employee", "أفضل موظف", "#fee2e2"),
        ]):
            card = QFrame()
            card.setProperty("card", True)
            card.setStyleSheet(f"QFrame{{background:{color};border:1px solid #dbe3ee;border-radius:14px;}}")
            box = QVBoxLayout(card)
            box.setContentsMargins(14, 10, 14, 10)
            t = QLabel(title_txt)
            t.setStyleSheet("color:#334155;font-size:12px;font-weight:700;")
            v = QLabel(str(self.snapshot.get(key, '-')))
            v.setStyleSheet("font-size:18px;font-weight:800;color:#0f172a;")
            v.setWordWrap(True)
            box.addWidget(t)
            box.addWidget(v)
            self.kpi_labels[key] = v
            kpis.addWidget(card, 0, idx)
        root.addLayout(kpis)

        charts_row = QHBoxLayout()
        charts_row.setSpacing(10)
        charts_row.addWidget(self._build_donut_card("توزيع التبس حسب الفرع", self.snapshot.get("branch_budget_pairs", [])), 1)
        charts_row.addWidget(self._build_donut_card("توزيع الصرف حسب الفرع", self.snapshot.get("branch_paid_pairs", [])), 1)
        root.addLayout(charts_row)

        self.bar_card = QFrame()
        self.bar_card.setProperty("card", True)
        bar_lay = QVBoxLayout(self.bar_card)
        bar_title = QLabel("أعلى الفروع بالتوزيع")
        bar_title.setStyleSheet("font-size:18px;font-weight:800;")
        bar_lay.addWidget(bar_title)
        self.chart3d = Simple3DBarChart()
        self.chart3d.set_title("أفضل الفروع (3D)")
        self.chart3d.set_data(self.snapshot.get("top6_paid", []))
        bar_lay.addWidget(self.chart3d)
        root.addWidget(self.bar_card)

        tables_row = QHBoxLayout()
        tables_row.setSpacing(10)
        self.tbl_summary = QTableWidget(0, 4)
        self.tbl_summary.setHorizontalHeaderLabels(["الفرع", "إجمالي التبس", "إجمالي التوزيع", "عدد الموظفين"])
        self.tbl_summary.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._fill_table(self.tbl_summary, self.snapshot.get("summary_rows", []))
        left = QFrame(); left.setProperty("card", True); ll=QVBoxLayout(left); ll.addWidget(QLabel("ملخص الفروع")); ll.addWidget(self.tbl_summary)

        self.tbl_top = QTableWidget(0, 4)
        self.tbl_top.setHorizontalHeaderLabels(["الكود", "اسم الموظف", "الوظيفة", "المبلغ"])
        self.tbl_top.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._fill_table(self.tbl_top, self.snapshot.get("top_employee_rows", []))
        right = QFrame(); right.setProperty("card", True); rl=QVBoxLayout(right); rl.addWidget(QLabel("أعلى الموظفين")); rl.addWidget(self.tbl_top)

        tables_row.addWidget(left, 1)
        tables_row.addWidget(right, 1)
        root.addLayout(tables_row)

    def _fill_table(self, tbl: QTableWidget, rows):
        tbl.setRowCount(0)
        for row in rows or []:
            r = tbl.rowCount()
            tbl.insertRow(r)
            for c, val in enumerate(row):
                tbl.setItem(r, c, QTableWidgetItem(str(val)))

    def _build_donut_card(self, title: str, pairs):
        frame = QFrame()
        frame.setProperty("card", True)
        lay = QVBoxLayout(frame)
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size:18px;font-weight:800;")
        lay.addWidget(lbl)

        series = QPieSeries()
        total = sum(float(v or 0) for _, v in (pairs or [])) or 1.0
        colors = ["#ef4444", "#f59e0b", "#10b981", "#3b82f6", "#8b5cf6", "#06b6d4"]
        for i, (name, value) in enumerate((pairs or [])[:6]):
            val = float(value or 0)
            sl = series.append(str(name), val)
            sl.setLabelVisible(True)
            sl.setLabel(f"{name} ({val:.0f})")
            try:
                sl.setColor(QColor(colors[i % len(colors)]))
            except Exception:
                pass

        chart = QChart()
        chart.addSeries(series)
        chart.legend().hide()
        chart.setBackgroundVisible(False)
        view = QChartView(chart)
        view.setMinimumHeight(260)
        lay.addWidget(view)

        legend = QLabel()
        legend.setWordWrap(True)
        parts = []
        for i, (name, value) in enumerate((pairs or [])[:6]):
            val = float(value or 0)
            pct = (val / total) * 100.0 if total else 0.0
            parts.append(f"• {name} ({val:.0f} | %{pct:.1f})")
        legend.setText("   ".join(parts) if parts else "لا توجد بيانات")
        legend.setStyleSheet("color:#334155;font-size:12px;font-weight:700;")
        lay.addWidget(legend)
        return frame


    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            target = max(260, int(self.height() * 0.34))
            for view in getattr(self, 'chart_views', []) or []:
                try:
                    view.setMinimumHeight(target)
                except Exception:
                    pass
        except Exception:
            pass

    def export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, "حفظ Excel", "tips_analytics.xlsx", "Excel Files (*.xlsx)")
        if not path:
            return
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Tips Analytics"
            ws.append(["النطاق", self.snapshot.get("scope_text", "-")])
            ws.append([])
            ws.append(["إجمالي التبس", self.snapshot.get("total_budget", "-")])
            ws.append(["إجمالي التوزيع", self.snapshot.get("total_paid", "-")])
            ws.append(["أفضل فرع", self.snapshot.get("best_branch", "-")])
            ws.append(["أفضل موظف", self.snapshot.get("best_employee", "-")])
            ws.append([])
            ws.append(["ملخص الفروع"])
            ws.append(["الفرع", "إجمالي التبس", "إجمالي التوزيع", "عدد الموظفين"])
            for row in self.snapshot.get("summary_rows", []):
                ws.append(list(row))
            ws.append([])
            ws.append(["أعلى الموظفين"])
            ws.append(["الكود", "اسم الموظف", "الوظيفة", "المبلغ"])
            for row in self.snapshot.get("top_employee_rows", []):
                ws.append(list(row))
            wb.save(path)
            _msg(self, "تم", "تم تصدير ملف Excel بنجاح.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر تصدير Excel.\n{e}")

    def export_pdf(self):
        try:
            unified_print_widget(self, title="تحليل ورسومات التبس")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر تصدير PDF.\n{e}")


class TipsAnalyticsProDialog(QDialog):
    def __init__(self, session_factory=None, month: str = "", branch: str = "الكل", parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.month = (month or "").strip()
        self.branch = normalize_branch_name(branch) if branch and branch != "الكل" else "الكل"
        self.setWindowTitle("تحليل التبس Pro")
        self.setWindowFlag(Qt.Window, True)
        self.setWindowFlag(Qt.WindowMinMaxButtonsHint, True)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(1240, 820)
        apply_tips_styles(self)

        self._helper = TipsTab(session_factory=session_factory, parent=None)
        try:
            self._helper.hide()
        except Exception:
            pass

        self._month_labels = []
        self._month_rows = {}
        self._month_summary = []
        self.chart_views = []

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        head = QFrame()
        head.setProperty('card', True)
        head.setStyleSheet("QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ffffff, stop:1 #f5f7fb);border:1px solid #e1e6f0;border-radius:16px;}")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 16)
        title = QLabel('تحليل التبس Pro')
        title.setStyleSheet('font-size:24px;font-weight:900;color:#0f172a;')
        self.lbl_scope = QLabel('')
        self.lbl_scope.setStyleSheet('color:#475569;font-size:12px;font-weight:700;')
        badge_row = QHBoxLayout()
        badge_row.setContentsMargins(0,0,0,0)
        badge_row.setSpacing(8)
        badge_row.addWidget(title)
        badge_row.addStretch(1)
        self.lbl_live_badge = QLabel('LIVE')
        self.lbl_live_badge.setStyleSheet('background:#E8F0FE;color:#2F80ED;border-radius:10px;padding:2px 8px;font-size:10px;font-weight:800;')
        badge_row.addWidget(self.lbl_live_badge)
        hl.addLayout(badge_row)
        hl.addWidget(self.lbl_scope)
        root.addWidget(head)

        tools = QHBoxLayout()
        self.btn_trend = QPushButton('📈 تحليل الاتجاه')
        self.btn_trend.clicked.connect(self._open_trend_dialog)
        self.btn_month_details = QPushButton('تفاصيل الشهر')
        self.btn_month_details.clicked.connect(self._open_selected_month)
        self.btn_excel = QPushButton('Excel')
        self.btn_excel.clicked.connect(self.export_excel)
        self.btn_pdf = QPushButton('PDF')
        self.btn_pdf.clicked.connect(self.export_pdf)
        self.btn_toggle_max = QPushButton('□')
        self.btn_toggle_max.setToolTip('تكبير / استعادة')
        self.btn_toggle_max.setFixedWidth(36)
        self.btn_toggle_max.clicked.connect(self._toggle_maximize_restore)
        self.btn_close = QPushButton('إغلاق')
        self.btn_close.clicked.connect(self.accept)
        tools.addWidget(self.btn_trend)
        tools.addWidget(self.btn_month_details)
        tools.addWidget(self.btn_excel)
        tools.addWidget(self.btn_pdf)
        tools.addWidget(self.btn_toggle_max)
        tools.addStretch(1)
        tools.addWidget(self.btn_close)
        root.addLayout(tools)

        self.kpi_grid = QGridLayout()
        self.kpi_labels = {}
        for idx, (key, ttl, bg) in enumerate([
            ('total_budget', 'إجمالي التبس', '#eef4ff'),
            ('total_paid', 'إجمالي التوزيع', '#ede9fe'),
            ('best_branch', 'أفضل فرع', '#dcfce7'),
            ('best_employee', 'أفضل موظف', '#fee2e2'),
            ('avg_paid', 'متوسط التوزيع', '#fef3c7'),
            ('active_branches', 'الفروع النشطة', '#ecfeff'),
        ]):
            card = QFrame(); card.setProperty('card', True)
            card.setStyleSheet(f"QFrame{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ffffff, stop:1 {bg});border:1px solid #dbe3ee;border-radius:14px;}}")
            lay = QVBoxLayout(card); lay.setContentsMargins(16,12,16,12)
            t = QLabel(ttl); t.setStyleSheet('color:#334155;font-size:12px;font-weight:800;')
            v = QLabel('-'); v.setStyleSheet('font-size:22px;font-weight:900;color:#0f172a;')
            v.setWordWrap(True)
            lay.addWidget(t); lay.addWidget(v)
            self.kpi_labels[key] = v
            self.kpi_grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(self.kpi_grid)

        mid = QHBoxLayout()
        mid.setSpacing(10)
        self.insights_card = QFrame(); self.insights_card.setProperty('card', True)
        self.insights_card.setStyleSheet('QFrame{background:#fffaf0;border:1px solid #fde7c2;border-radius:16px;}')
        il = QVBoxLayout(self.insights_card); il.setContentsMargins(14,14,14,14)
        insights_head = QHBoxLayout(); insights_head.setContentsMargins(0,0,0,0)
        lbl_ins = QLabel('Smart Insights'); lbl_ins.setStyleSheet('color:#0f172a;font-size:13px;font-weight:900;')
        badge_ins = QLabel('AI'); badge_ins.setStyleSheet('background:#fff1d6;color:#b45309;border-radius:10px;padding:2px 8px;font-size:10px;font-weight:900;')
        insights_head.addWidget(lbl_ins); insights_head.addStretch(1); insights_head.addWidget(badge_ins)
        il.addLayout(insights_head)
        self.lbl_insights = QLabel('')
        self.lbl_insights.setWordWrap(True)
        self.lbl_insights.setStyleSheet('color:#334155;font-size:12px;font-weight:700;line-height:1.6;')
        il.addWidget(self.lbl_insights)
        mid.addWidget(self.insights_card, 1)

        trend_card = QFrame(); trend_card.setProperty('card', True)
        trend_card.setStyleSheet('QFrame{background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;}')
        tl = QVBoxLayout(trend_card); tl.setContentsMargins(14,14,14,14)
        trend_head = QHBoxLayout(); trend_head.setContentsMargins(0,0,0,0)
        trend_title_wrap = QVBoxLayout(); trend_title_wrap.setContentsMargins(0,0,0,0); trend_title_wrap.setSpacing(2)
        trend_title = QLabel('اتجاه التوزيع خلال آخر 6 شهور'); trend_title.setStyleSheet('color:#0f172a;font-size:13px;font-weight:900;')
        trend_sub = QLabel('آخر تحديث: الآن'); trend_sub.setStyleSheet('color:#64748b;font-size:10px;font-weight:700;')
        trend_title_wrap.addWidget(trend_title); trend_title_wrap.addWidget(trend_sub)
        trend_head.addLayout(trend_title_wrap)
        trend_head.addStretch(1)
        trend_badge = QLabel('LIVE'); trend_badge.setStyleSheet('background:#E8F0FE;color:#2F80ED;border-radius:10px;padding:2px 8px;font-size:10px;font-weight:800;')
        trend_head.addWidget(trend_badge)
        tl.addLayout(trend_head)
        self.trend_chart = Simple3DBarChart()
        self.trend_chart.setMinimumHeight(320)
        self.trend_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        tl.addWidget(self.trend_chart)
        self.chart_views.append(self.trend_chart)
        mid.addWidget(trend_card, 2)
        root.addLayout(mid)

        tables = QHBoxLayout()
        tables.setSpacing(10)
        self.tbl_summary = QTableWidget(0, 4)
        self.tbl_summary.setHorizontalHeaderLabels(['الفرع', 'إجمالي التبس', 'إجمالي التوزيع', 'عدد الموظفين'])
        self.tbl_summary.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_summary.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_summary.cellDoubleClicked.connect(self._open_branch_details)
        left = QFrame(); left.setProperty('card', True); left.setStyleSheet('QFrame{background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;}'); ll = QVBoxLayout(left); ll.setContentsMargins(14,14,14,14); ll.addWidget(QLabel('ملخص الفروع')); ll.addWidget(self.tbl_summary)

        self.tbl_top = QTableWidget(0, 4)
        self.tbl_top.setHorizontalHeaderLabels(['الكود', 'اسم الموظف', 'الوظيفة', 'المبلغ'])
        self.tbl_top.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_top.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_top.cellDoubleClicked.connect(self._open_employee_details)
        right = QFrame(); right.setProperty('card', True); right.setStyleSheet('QFrame{background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;}'); rl = QVBoxLayout(right); rl.setContentsMargins(14,14,14,14); rl.addWidget(QLabel('أعلى الموظفين')); rl.addWidget(self.tbl_top)

        tables.addWidget(left, 1)
        tables.addWidget(right, 1)
        root.addLayout(tables, 1)

        self.refresh_view()

    def _toggle_maximize_restore(self):
        try:
            if self.isMaximized():
                self.showNormal()
                try:
                    self.btn_toggle_max.setText('□')
                except Exception:
                    pass
            else:
                self.showMaximized()
                try:
                    self.btn_toggle_max.setText('❐')
                except Exception:
                    pass
        except Exception:
            pass

    def _month_parts(self):
        try:
            y, m = [int(x) for x in (self.month or '').split('-', 1)]
            return y, m
        except Exception:
            now = _dt.datetime.now()
            return now.year, now.month

    def _last_6_months(self):
        y, m = self._month_parts()
        out = []
        for i in range(5, -1, -1):
            mm = m - i
            yy = y
            while mm <= 0:
                mm += 12
                yy -= 1
            while mm > 12:
                mm -= 12
                yy += 1
            out.append((yy, mm, f'{yy:04d}-{mm:02d}'))
        return out

    def _collect_month_data(self, year: int, month: int):
        sess = self._helper._sess()
        if not sess:
            return {'summary_rows': [], 'top_employee_rows': [], 'total_budget': 0.0, 'total_paid': 0.0}
        try:
            rows = self._helper._analysis_rows(sess, year, month)
            budget_rows = self._helper._load_budget_rows_canonical(sess, year, month)
            budget_map = {}
            for rec in budget_rows or []:
                br = rec.get('branch')
                if self.branch != 'الكل' and br != self.branch:
                    continue
                budget_map[br] = float(rec.get('amount', 0) or 0)
            if self.branch != 'الكل':
                rows = [r for r in rows if str(r.get('branch') or '').strip() == self.branch]
            by_branch_paid = {}
            by_branch_cnt = {}
            top_rows = []
            for r in rows:
                br = str(r.get('branch') or 'غير محدد').strip()
                amt = float(r.get('amount') or 0.0)
                by_branch_paid[br] = by_branch_paid.get(br, 0.0) + amt
                by_branch_cnt[br] = by_branch_cnt.get(br, 0) + 1
                top_rows.append((r.get('code',''), r.get('name',''), r.get('role',''), f'{amt:.2f}'))
            branches = sorted(set(list(budget_map.keys()) + list(by_branch_paid.keys())))
            summary_rows = []
            for br in branches:
                summary_rows.append((br, f"{budget_map.get(br, 0.0):.2f}", f"{by_branch_paid.get(br, 0.0):.2f}", str(by_branch_cnt.get(br, 0))))
            top_rows = sorted(top_rows, key=lambda x: float(x[3]), reverse=True)[:10]
            return {
                'summary_rows': summary_rows,
                'top_employee_rows': top_rows,
                'raw_rows': rows,
                'total_budget': sum(budget_map.values()),
                'total_paid': sum(by_branch_paid.values()),
                'best_branch': max(by_branch_paid.items(), key=lambda x: x[1])[0] if by_branch_paid else '-',
                'best_employee': top_rows[0][1] if top_rows else '-',
                'active_branches': len([b for b in branches if by_branch_cnt.get(b, 0) > 0]),
            }
        finally:
            try:
                sess.close()
            except Exception:
                pass

    def refresh_view(self):
        month_data = self._collect_month_data(*self._month_parts())
        self.kpi_labels['total_budget'].setText(f"{month_data.get('total_budget', 0.0):,.2f}")
        self.kpi_labels['total_paid'].setText(f"{month_data.get('total_paid', 0.0):,.2f}")
        self.kpi_labels['best_branch'].setText(str(month_data.get('best_branch', '-')))
        self.kpi_labels['best_employee'].setText(str(month_data.get('best_employee', '-')))
        avg_paid = 0.0
        labels = []
        trend_pairs = []
        self._month_rows = {}
        self._month_summary = []
        for yy, mm, ym in self._last_6_months():
            d = self._collect_month_data(yy, mm)
            labels.append(ym)
            trend_pairs.append((ym, float(d.get('total_paid', 0.0))))
            self._month_rows[ym] = d.get('raw_rows', [])
            self._month_summary.append((ym, float(d.get('total_paid', 0.0)), float(d.get('total_budget', 0.0))))
        self._month_labels = list(labels)
        avg_paid = (sum(v for _, v in trend_pairs) / len(trend_pairs)) if trend_pairs else 0.0
        self.kpi_labels['avg_paid'].setText(f"{avg_paid:,.2f}")
        self.kpi_labels['active_branches'].setText(str(month_data.get('active_branches', 0)))
        self.lbl_scope.setText(f"الشهر المرجعي: {self.month or '-'} | الفرع: {self.branch}")
        self.trend_chart.set_title('إجمالي التوزيع خلال آخر 6 شهور')
        self.trend_chart.set_data(trend_pairs)
        self._fill_table(self.tbl_summary, month_data.get('summary_rows', []))
        self._fill_table(self.tbl_top, month_data.get('top_employee_rows', []))
        peak = max(trend_pairs, key=lambda x: x[1])[0] if trend_pairs else '-'
        low = min(trend_pairs, key=lambda x: x[1])[0] if trend_pairs else '-'
        current_paid = float(month_data.get('total_paid', 0.0))
        insight_lines = [
            f'• أعلى شهر توزيع: {peak}.',
            f'• أقل شهر توزيع: {low}.',
            f'• أفضل فرع حاليًا: {month_data.get("best_branch", "-")}.',
            f'• أعلى موظف حاليًا: {month_data.get("best_employee", "-")}.',
        ]
        if current_paid > avg_paid:
            insight_lines.append(f'• التوزيع الحالي أعلى من المتوسط بمقدار {current_paid - avg_paid:,.2f}.')
        else:
            insight_lines.append(f'• التوزيع الحالي أقل من المتوسط بمقدار {avg_paid - current_paid:,.2f}.')
        self.lbl_insights.setText("\n".join(insight_lines))

    def _fill_table(self, tbl, rows):
        tbl.setRowCount(0)
        for row in rows or []:
            r = tbl.rowCount(); tbl.insertRow(r)
            for c, val in enumerate(row):
                tbl.setItem(r, c, QTableWidgetItem(str(val)))

    def _open_branch_details(self, row, _col):
        try:
            branch = self.tbl_summary.item(row, 0).text().strip()
        except Exception:
            return
        yy, mm = self._month_parts()
        data = self._collect_month_data(yy, mm)
        rows = [r for r in data.get('raw_rows', []) if str(r.get('branch') or '').strip() == branch]
        self._show_details_dialog(f'تفاصيل فرع {branch}', rows)

    def _open_employee_details(self, row, _col):
        try:
            code = self.tbl_top.item(row, 0).text().strip()
        except Exception:
            return
        yy, mm = self._month_parts()
        data = self._collect_month_data(yy, mm)
        rows = [r for r in data.get('raw_rows', []) if str(r.get('code') or '').strip() == code]
        self._show_details_dialog(f'تفاصيل الموظف {code}', rows)


    def _open_trend_dialog(self):
        dlg = TipsTrendDialog(
            month=self.month,
            branch=self.branch,
            trend_pairs=list(self._month_summary),
            parent=self,
        )
        dlg.exec()

    def _open_selected_month(self):
        ym = self._month_labels[-1] if self._month_labels else (self.month or '')
        if self._month_summary:
            ym = self._month_summary[-1][0]
        rows = self._month_rows.get(ym, [])
        self._show_details_dialog(f'تفاصيل شهر {ym}', rows)

    def _show_details_dialog(self, title, rows):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(980, 640)
        apply_tips_styles(dlg)
        root = QVBoxLayout(dlg)
        root.addWidget(QLabel(title))
        tbl = QTableWidget(0, 8)
        tbl.setHorizontalHeaderLabels(['الكود','الاسم','الفرع','الوظيفة','النقاط','قيمة البنط','السلفة','المبلغ'])
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for row in rows or []:
            r = tbl.rowCount(); tbl.insertRow(r)
            vals = [row.get('code',''), row.get('name',''), row.get('branch',''), row.get('role',''), row.get('points',''), f"{float(row.get('point_value') or 0.0):.2f}", f"{float(row.get('advance') or 0.0):.2f}", f"{float(row.get('amount') or 0.0):.2f}"]
            for c, v in enumerate(vals):
                tbl.setItem(r, c, QTableWidgetItem(str(v)))
        root.addWidget(tbl)
        btn = QPushButton('إغلاق'); btn.clicked.connect(dlg.accept); root.addWidget(btn)
        dlg.exec()

    def export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, 'حفظ Excel', 'tips_pro.xlsx', 'Excel Files (*.xlsx)')
        if not path:
            return
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = 'Tips Pro'
            ws.append(['الشهر المرجعي', self.month])
            ws.append(['الفرع', self.branch])
            ws.append([])
            for key, title in [('total_budget','إجمالي التبس'), ('total_paid','إجمالي التوزيع'), ('best_branch','أفضل فرع'), ('best_employee','أفضل موظف'), ('avg_paid','متوسط التوزيع'), ('active_branches','الفروع النشطة')]:
                ws.append([title, self.kpi_labels[key].text()])
            ws.append([])
            ws.append(['ملخص الفروع'])
            ws.append(['الفرع', 'إجمالي التبس', 'إجمالي التوزيع', 'عدد الموظفين'])
            for r in range(self.tbl_summary.rowCount()):
                ws.append([self.tbl_summary.item(r, c).text() if self.tbl_summary.item(r, c) else '' for c in range(4)])
            ws.append([])
            ws.append(['أعلى الموظفين'])
            ws.append(['الكود', 'اسم الموظف', 'الوظيفة', 'المبلغ'])
            for r in range(self.tbl_top.rowCount()):
                ws.append([self.tbl_top.item(r, c).text() if self.tbl_top.item(r, c) else '' for c in range(4)])
            wb.save(path)
            _msg(self, 'تم', 'تم تصدير Excel بنجاح.')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير Excel.\n{e}')

    def export_pdf(self):
        try:
            unified_print_widget(self, self, title='تحليل التبس Pro')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير PDF.\n{e}')





class TipsTrendDialog(QDialog):
    def __init__(self, month: str = "", branch: str = "الكل", trend_pairs=None, parent=None):
        super().__init__(parent)
        self.month = (month or '').strip()
        self.branch = branch or 'الكل'
        self.trend_pairs = []
        for row in trend_pairs or []:
            try:
                if len(row) >= 2:
                    ym = str(row[0])
                    val = float(row[1] or 0.0)
                    self.trend_pairs.append((ym, val))
            except Exception:
                pass
        self.setWindowTitle('تحليل الاتجاه — التبس')
        self.setWindowFlag(Qt.Window, True)
        self.setWindowFlag(Qt.WindowMinMaxButtonsHint, True)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(980, 620)
        apply_tips_styles(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        head = QFrame()
        head.setProperty('card', True)
        head.setStyleSheet('QFrame{background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;}')
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 12, 14, 12)
        wrap = QVBoxLayout()
        title = QLabel('اتجاه التوزيع خلال آخر 6 شهور')
        title.setStyleSheet('font-size:24px;font-weight:900;color:#0f172a;')
        scope = QLabel(f'الشهر المرجعي: {self.month or "-"} | الفرع: {self.branch}')
        scope.setStyleSheet('color:#475569;font-size:12px;font-weight:700;')
        wrap.addWidget(title)
        wrap.addWidget(scope)
        hl.addLayout(wrap)
        hl.addStretch(1)
        badge = QLabel('LIVE')
        badge.setStyleSheet('background:#E8F0FE;color:#2F80ED;border-radius:10px;padding:2px 8px;font-size:10px;font-weight:800;')
        hl.addWidget(badge)
        root.addWidget(head)

        tools = QHBoxLayout()
        self.btn_excel = QPushButton('Excel')
        self.btn_excel.clicked.connect(self.export_excel)
        self.btn_pdf = QPushButton('PDF')
        self.btn_pdf.clicked.connect(self.export_pdf)
        self.btn_toggle = QPushButton('□')
        self.btn_toggle.setFixedWidth(36)
        self.btn_toggle.clicked.connect(self._toggle_maximize_restore)
        self.btn_close = QPushButton('إغلاق')
        self.btn_close.clicked.connect(self.accept)
        tools.addWidget(self.btn_excel)
        tools.addWidget(self.btn_pdf)
        tools.addWidget(self.btn_toggle)
        tools.addStretch(1)
        tools.addWidget(self.btn_close)
        root.addLayout(tools)

        body = QFrame()
        body.setProperty('card', True)
        body.setStyleSheet('QFrame{background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;}')
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14,14,14,14)
        self.chart = Simple3DBarChart()
        self.chart.set_title('إجمالي التوزيع خلال آخر 6 شهور')
        self.chart.setMinimumHeight(360)
        self.chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.chart.set_data(self.trend_pairs)
        bl.addWidget(self.chart)
        root.addWidget(body, 1)

        footer = QLabel('زر تفاصيل الشهر منفصل في الشاشة الرئيسية للتفاصيل.')
        footer.setStyleSheet('color:#64748b;font-size:11px;font-weight:700;')
        root.addWidget(footer)

    def _toggle_maximize_restore(self):
        if self.isMaximized():
            self.showNormal()
            self.btn_toggle.setText('□')
        else:
            self.showMaximized()
            self.btn_toggle.setText('❐')

    def export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, 'حفظ Excel', 'tips_trend.xlsx', 'Excel Files (*.xlsx)')
        if not path:
            return
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = 'Tips Trend'
            ws.append(['الشهر المرجعي', self.month])
            ws.append(['الفرع', self.branch])
            ws.append([])
            ws.append(['الشهر', 'إجمالي التوزيع'])
            for ym, val in self.trend_pairs:
                ws.append([ym, float(val or 0.0)])
            wb.save(path)
            _msg(self, 'تم', 'تم تصدير Excel بنجاح.')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير Excel.\n{e}')

    def export_pdf(self):
        try:
            unified_print_widget(self, self, title='تحليل الاتجاه — التبس')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير PDF.\n{e}')


class TipsDialog(QDialog):
    def __init__(self, session_factory=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("التبس")
        self.setMinimumSize(1150, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        w = TipsTab(session_factory=session_factory, parent=self)
        apply_tips_styles(self)
        apply_tips_styles(w)
        lay.addWidget(w)


class TipsTab(QWidget):
    def __init__(self, session_factory=None, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        _ensure_tips_month_lock_table()

        # schema / columns (set during migration)
        self._budgets_amount_col = "total_amount"
        self._budgets_point_col = "point_value"
        self._emp_code_col = "code"
        self._emp_name_col = "name"
        self._emp_branch_col = "branch"
        self._emp_role_col = None  # detected
        self._emp_cols = []  # type: List[str]

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self.tab_budgets = QWidget()
        self.tab_roles = QWidget()
        self.tab_distribution = QWidget()
        self.tab_analysis = QWidget()

        self.tabs.addTab(self.tab_budgets, "أرصدة الفروع")
        self.tabs.addTab(self.tab_roles, "نقاط الوظائف")
        self.tabs.addTab(self.tab_distribution, "التوزيع")
        self.tabs.addTab(self.tab_analysis, "تحليل (3D)")

        self._build_budgets_tab()
        self._build_roles_tab()
        self._build_distribution_tab()
        self._build_analysis_tab()

        try:
            self._migrate_and_detect_schema()
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر ترقية/كشف جداول التبس تلقائياً.\n{e}")

        try:
            self.reload_all()
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر تحميل بيانات التبس.\n{e}")

    def _sess(self):
        if not self.session_factory:
            return None
        return self.session_factory()

    # ---------- low level sqlite helpers ----------
    def _exec(self, sess, sql: str, params: Optional[tuple] = None):
        params = params or ()
        conn = sess.connection().connection  # type: ignore
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return cur

    def _fetchall(self, sess, sql: str, params: Optional[tuple] = None):
        cur = self._exec(sess, sql, params)
        try:
            return cur.fetchall()
        except Exception:
            return []

    def _table_cols(self, sess, table: str) -> List[str]:
        try:
            rows = self._fetchall(sess, f"PRAGMA table_info({table})")
            return [r[1] for r in rows]
        except Exception:
            return []

    def _table_exists(self, sess, table: str) -> bool:
        try:
            rows = self._fetchall(sess, "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
            return len(rows) > 0
        except Exception:
            return False

    def _ensure_col(self, sess, table: str, col: str, ddl: str):
        cols = self._table_cols(sess, table)
        if col not in cols:
            try:
                self._exec(sess, f"ALTER TABLE {table} ADD COLUMN {ddl}")
            except Exception:
                pass

    # ---------- tips month lock ----------
    def _lock_key(self) -> tuple:
        # distribution tab uses cmb_branch
        branch_widget = getattr(self, "cmb_branch", None) or getattr(self, "cb_branch", None)
        branch = (branch_widget.currentText() if branch_widget else "")
        branch = (branch or "").strip()
        year = int(self.sp_year.value())
        month = int(self.sp_month.value())
        return branch, year, month

    def _is_month_locked(self, branch: str, year: int, month: int) -> bool:
        try:
            con = sqlite3.connect(_safe_db_path())
            cur = con.cursor()
            cur.execute(
                "SELECT locked FROM tips_month_lock WHERE branch=? AND year=? AND month=?",
                (branch, year, month),
            )
            row = cur.fetchone()
            con.close()
            return bool(row and int(row[0]) == 1)
        except Exception:
            return False

    def _set_month_locked(self, branch: str, year: int, month: int, locked: bool) -> None:
        try:
            con = sqlite3.connect(_safe_db_path())
            cur = con.cursor()
            cur.execute(
                """
                INSERT INTO tips_month_lock(branch,year,month,locked,closed_at,closed_by)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(branch,year,month) DO UPDATE SET
                  locked=excluded.locked,
                  closed_at=excluded.closed_at,
                  closed_by=excluded.closed_by
                """,
                (
                    branch,
                    year,
                    month,
                    1 if locked else 0,
                    datetime.now().isoformat(timespec="seconds") if locked else None,
                    "admin",
                ),
            )
            con.commit()
            con.close()
        except Exception:
            pass

    def _refresh_lock_ui(self) -> None:
        try:
            branch, year, month = self._lock_key()
            locked = self._is_month_locked(branch, year, month)
            if hasattr(self, "lbl_lock_status"):
                self.lbl_lock_status.setText("الحالة: مقفول" if locked else "الحالة: مفتوح")
            # Disable editing when locked
            editable = not locked
            for wname in [
                "btn_add_dist_row",
                "btn_calc_branch_dist",
                "btn_save_dist",
                "btn_save_days",
            ]:
                if hasattr(self, wname):
                    getattr(self, wname).setEnabled(editable)
            if hasattr(self, "tbl_dist"):
                self.tbl_dist.setEnabled(True)  # still view
                self.tbl_dist.setEditTriggers(
                    QAbstractItemView.AllEditTriggers if editable else QAbstractItemView.NoEditTriggers
                )
        except Exception:
            pass

    # ---------- migration + detect ----------
    def _migrate_and_detect_schema(self) -> None:
        sess = self._sess()
        if not sess:
            return

        # Create base tables (flexible)
        # budgets: some DBs had 'amount' NOT NULL, others 'total_amount'
        self._exec(sess, """
            CREATE TABLE IF NOT EXISTS tips_branch_budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                branch TEXT,
                year INTEGER,
                month INTEGER,
                total_amount REAL DEFAULT 0,
                amount REAL DEFAULT 0,
                point_value REAL DEFAULT 0,
                point_val REAL DEFAULT 0
            )
        """)
        self._exec(sess, """
            CREATE TABLE IF NOT EXISTS tips_role_point_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT,
                year INTEGER,
                month INTEGER,
                points INTEGER DEFAULT 0
            )
        """)
        self._exec(sess, """
            CREATE TABLE IF NOT EXISTS tips_employee_advances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code TEXT,
                year INTEGER,
                month INTEGER,
                advance_amount REAL DEFAULT 0
            )
        """)
        self._exec(sess, """
            CREATE TABLE IF NOT EXISTS tips_employee_workdays (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code TEXT,
                year INTEGER,
                month INTEGER,
                work_days INTEGER DEFAULT 0
            )
        """)

        # Ensure required columns exist (older tables)
        for col, ddl in [
            ("branch", "branch TEXT"),
            ("year", "year INTEGER"),
            ("month", "month INTEGER"),
            ("total_amount", "total_amount REAL DEFAULT 0"),
            ("amount", "amount REAL DEFAULT 0"),
            ("point_value", "point_value REAL DEFAULT 0"),
            ("point_val", "point_val REAL DEFAULT 0"),
        ]:
            self._ensure_col(sess, "tips_branch_budgets", col, ddl)

        for col, ddl in [
            ("role", "role TEXT"),
            ("year", "year INTEGER"),
            ("month", "month INTEGER"),
            ("points", "points INTEGER DEFAULT 0"),
        ]:
            self._ensure_col(sess, "tips_role_point_settings", col, ddl)

        for col, ddl in [
            ("employee_code", "employee_code TEXT"),
            ("year", "year INTEGER"),
            ("month", "month INTEGER"),
            ("advance_amount", "advance_amount REAL DEFAULT 0"),
        ]:
            self._ensure_col(sess, "tips_employee_advances", col, ddl)

        for col, ddl in [
            ("employee_code", "employee_code TEXT"),
            ("year", "year INTEGER"),
            ("month", "month INTEGER"),
            ("work_days", "work_days INTEGER DEFAULT 0"),
        ]:
            self._ensure_col(sess, "tips_employee_workdays", col, ddl)

        # pick actual columns for budgets
        cols_b = self._table_cols(sess, "tips_branch_budgets")
        self._budgets_amount_col = "total_amount" if "total_amount" in cols_b else ("amount" if "amount" in cols_b else "total_amount")
        self._budgets_point_col = "point_value" if "point_value" in cols_b else ("point_val" if "point_val" in cols_b else "point_value")

        # detect employees schema
        if self._table_exists(sess, "employees"):
            self._emp_cols = self._table_cols(sess, "employees")
            # must-have columns
            if "code" in self._emp_cols:
                self._emp_code_col = "code"
            elif "emp_code" in self._emp_cols:
                self._emp_code_col = "emp_code"

            if "name" in self._emp_cols:
                self._emp_name_col = "name"
            elif "full_name" in self._emp_cols:
                self._emp_name_col = "full_name"

            if "branch" in self._emp_cols:
                self._emp_branch_col = "branch"
            elif "branch_name" in self._emp_cols:
                self._emp_branch_col = "branch_name"

            # role/job column candidates
            candidates = ["role", "job", "job_title", "position", "title", "وظيفة", "الوظيفة"]
            for c in candidates:
                if c in self._emp_cols:
                    self._emp_role_col = c
                    break

        sess.close()

    # -------- UI --------
    def _build_budgets_tab(self):
        lay = QVBoxLayout(self.tab_budgets)

        top = QHBoxLayout()
        lay.addLayout(top)

        top.addWidget(QLabel("السنة:"))
        self.sp_year = QSpinBox()
        self.sp_year.setRange(2000, 2100)
        self.sp_year.setValue(_dt.datetime.now().year)
        top.addWidget(self.sp_year)

        top.addWidget(QLabel("الشهر:"))
        self.sp_month = QSpinBox()
        self.sp_month.setRange(1, 12)
        self.sp_month.setValue(_dt.datetime.now().month)
        top.addWidget(self.sp_month)

        self.btn_reload = QPushButton("تحديث")
        self.btn_reload.clicked.connect(self.reload_all)
        top.addWidget(self.btn_reload)

        self.btn_auto_fill_branches = QPushButton("إضافة الفروع الموجودة تلقائياً")
        self.btn_auto_fill_branches.clicked.connect(self.auto_fill_branches)
        top.addWidget(self.btn_auto_fill_branches)

        top.addStretch(1)

        self.lbl_total_all = QLabel("إجمالي التبس (كل الفروع): 0.00")
        lay.addWidget(self.lbl_total_all)

        self.tbl_budgets = QTableWidget(0, 3)
        self.tbl_budgets.setHorizontalHeaderLabels(["الفرع", "رصيد التبس", "قيمة البنط"])
        lay.addWidget(self.tbl_budgets)

        btns = QHBoxLayout()
        lay.addLayout(btns)
        self.btn_save_budgets = QPushButton("حفظ أرصدة الفروع")
        self.btn_save_budgets.clicked.connect(self.save_branch_budgets)
        btns.addWidget(self.btn_save_budgets)
        self.btn_export_budgets = QPushButton("تصدير Excel")
        self.btn_export_budgets.clicked.connect(self.export_budgets_excel)
        btns.addWidget(self.btn_export_budgets)
        self.btn_import_budgets = QPushButton("استيراد Excel")
        self.btn_import_budgets.clicked.connect(self.import_budgets_excel)
        btns.addWidget(self.btn_import_budgets)
        self.btn_print_budgets = QPushButton("طباعة")
        self.btn_print_budgets.clicked.connect(lambda: self._print_widget(self.tbl_budgets, "Budgets"))
        btns.addWidget(self.btn_print_budgets)
        btns.addStretch(1)

    def _build_roles_tab(self):
        lay = QVBoxLayout(self.tab_roles)

        top = QHBoxLayout()
        lay.addLayout(top)
        self.btn_auto_fill_roles = QPushButton("إضافة الوظائف الموجودة تلقائياً")
        self.btn_auto_fill_roles.clicked.connect(self.auto_fill_roles)
        top.addWidget(self.btn_auto_fill_roles)
        top.addStretch(1)

        self.tbl_roles = QTableWidget(0, 2)
        self.tbl_roles.setHorizontalHeaderLabels(["الوظيفة", "عدد البنود/النقاط"])
        lay.addWidget(self.tbl_roles)

        btns = QHBoxLayout()
        lay.addLayout(btns)
        self.btn_save_roles = QPushButton("حفظ نقاط الوظائف")
        self.btn_export_roles = QPushButton("تصدير Excel")
        self.btn_export_roles.clicked.connect(self.export_roles_excel)
        self.btn_import_roles = QPushButton("استيراد Excel")
        self.btn_import_roles.clicked.connect(self.import_roles_excel)
        self.btn_print_roles = QPushButton("طباعة")
        self.btn_print_roles.clicked.connect(lambda: self._print_widget(self.tbl_roles, "Roles"))

        self.btn_save_roles.clicked.connect(self.save_role_points)
        btns.addWidget(self.btn_save_roles)
        btns.addWidget(self.btn_export_roles)
        btns.addWidget(self.btn_import_roles)
        btns.addWidget(self.btn_print_roles)
        btns.addStretch(1)

    def _build_distribution_tab(self):
        lay = QVBoxLayout(self.tab_distribution)

        # employee quick add
        row = QHBoxLayout()
        lay.addLayout(row)

        row.addWidget(QLabel("الفرع:"))
        self.cmb_branch = QComboBox()
        row.addWidget(self.cmb_branch)

        row.addSpacing(12)
        row.addWidget(QLabel("اسم الموظف:"))
        self.ed_emp_name = QLineEdit()
        self.ed_emp_name.setPlaceholderText("اكتب اسم الموظف…")
        row.addWidget(self.ed_emp_name, 2)

        row.addWidget(QLabel("الكود:"))
        self.ed_emp_code = QLineEdit()
        self.ed_emp_code.setReadOnly(True)
        row.addWidget(self.ed_emp_code)

        row.addWidget(QLabel("الوظيفة:"))
        self.ed_emp_role = QLineEdit()
        self.ed_emp_role.setReadOnly(True)
        row.addWidget(self.ed_emp_role, 1)

        row.addWidget(QLabel("أيام العمل (اختياري):"))
        self.ed_work_days = QSpinBox()
        self.ed_work_days.setRange(0, 31)
        self.ed_work_days.setValue(0)
        row.addWidget(self.ed_work_days)

        self.chk_use_days = QCheckBox("احتساب الأيام في التوزيع")
        self.chk_use_days.setChecked(False)
        row.addWidget(self.chk_use_days)

        self.btn_add_emp = QPushButton("إضافة للجدول")
        self.btn_add_emp.clicked.connect(self.add_selected_employee_to_table)
        row.addWidget(self.btn_add_emp)

        row2 = QHBoxLayout()
        lay.addLayout(row2)
        self.btn_calc = QPushButton("حساب التوزيع للفرع")
        self.btn_calc.clicked.connect(self.calc_distribution)
        row2.addWidget(self.btn_calc)

        self.lbl_branch_total = QLabel("إجمالي التبس للفرع: 0.00   |   قيمة البنط: 0.00")
        row2.addWidget(self.lbl_branch_total)

        # month lock controls (tips only)
        self.lbl_lock_status = QLabel("الحالة: ...")
        self.btn_lock_month = QPushButton("قفل شهر التبس")
        self.btn_unlock_month = QPushButton("فتح الشهر")
        self.btn_lock_month.clicked.connect(self.lock_current_month)
        self.btn_unlock_month.clicked.connect(self.unlock_current_month)
        row2.addWidget(self.lbl_lock_status)
        row2.addWidget(self.btn_lock_month)
        row2.addWidget(self.btn_unlock_month)
        row2.addStretch(1)

        self.tbl_dist = QTableWidget(0, 9)
        self.tbl_dist.setHorizontalHeaderLabels([
            "الكود", "اسم الموظف", "الوظيفة", "عدد البنود", "قيمة البنط", "أيام العمل", "احتساب الأيام", "سلفة التبس", "المستحق"
        ])
        lay.addWidget(self.tbl_dist)

        btns = QHBoxLayout()
        lay.addLayout(btns)
        self.btn_save_adv = QPushButton("حفظ سلف التبس")
        self.btn_save_adv.clicked.connect(self.save_advances_from_table)
        btns.addWidget(self.btn_save_adv)

        self.btn_save_days = QPushButton("حفظ أيام العمل")
        self.btn_save_days.clicked.connect(self.save_workdays_from_table)
        btns.addWidget(self.btn_save_days)

        self.btn_export = QPushButton("Excel تصدير")
        self.btn_import = QPushButton("Excel استيراد")
        self.btn_print = QPushButton("طباعة")
        self.btn_export.clicked.connect(self.export_distribution_to_excel)
        self.btn_import.clicked.connect(self.import_distribution_from_excel)
        self.btn_print.clicked.connect(self.print_distribution)
        btns.addWidget(self.btn_export)
        btns.addWidget(self.btn_import)
        btns.addWidget(self.btn_print)

        btns.addStretch(1)

        # refresh lock status on selection changes
        self.cmb_branch.currentTextChanged.connect(lambda _=None: self._refresh_lock_ui())
        if hasattr(self, "sp_year"):
            self.sp_year.valueChanged.connect(lambda _=None: self._refresh_lock_ui())
        # NOTE: month spinbox is named sp_month (not sb_month)
        self.sp_month.valueChanged.connect(lambda _=None: self._refresh_lock_ui())

    def _build_analysis_tab(self):
        lay = QVBoxLayout(self.tab_analysis)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("تحليل التبس")
        title.setStyleSheet("font-size:18px;font-weight:700;")
        head.addWidget(title)
        self.btn_refresh_analysis = QPushButton("تحديث التحليل")
        self.btn_refresh_analysis.clicked.connect(self.refresh_analysis)
        head.addWidget(self.btn_refresh_analysis)
        self.btn_analysis_dialog = QPushButton("📊 الرسومات والتحليل")
        self.btn_analysis_dialog.clicked.connect(self.open_analysis_dialog)
        head.addWidget(self.btn_analysis_dialog)
        head.addStretch(1)
        lay.addLayout(head)

        self.lbl_analysis_note = QLabel("تحليل شهري حيّ للتبس مبني على أرصدة الفروع + نقاط الوظائف + سلف التبس + أيام العمل، بنفس فكرة شاشات التحليل الأخرى.")
        self.lbl_analysis_note.setWordWrap(True)
        self.lbl_analysis_note.setStyleSheet("background:#ffffff;border:1px solid #dbe3ee;border-radius:12px;padding:10px 12px;font-weight:600;")
        lay.addWidget(self.lbl_analysis_note)

        kpi_grid = QGridLayout()
        kpi_grid.setHorizontalSpacing(10)
        kpi_grid.setVerticalSpacing(10)
        self.analysis_kpis = {}
        for idx, (label, key) in enumerate([
            ("إجمالي التبس", "total_budget"),
            ("إجمالي التوزيع", "total_paid"),
            ("أفضل فرع", "best_branch"),
            ("أفضل موظف", "best_employee"),
        ]):
            card = QFrame()
            card.setProperty("card", True)
            box = QVBoxLayout(card)
            box.setContentsMargins(12, 10, 12, 10)
            t = QLabel(label)
            t.setStyleSheet("color:#64748b;font-size:12px;")
            v = QLabel("-")
            v.setStyleSheet("font-size:18px;font-weight:800;color:#0f172a;")
            v.setWordWrap(True)
            box.addWidget(t)
            box.addWidget(v)
            self.analysis_kpis[key] = v
            kpi_grid.addWidget(card, 0, idx)
        lay.addLayout(kpi_grid)

        lay.addWidget(QLabel("مخطط 3D (أعلى 6 فروع حسب التوزيع الحالي):"))
        self.chart3d = Simple3DBarChart()
        self.chart3d.set_title("أفضل الفروع (3D)")
        lay.addWidget(self.chart3d)

        lay.addWidget(QLabel("ملخص التحليل الحالي:"))
        self.tbl_analysis = QTableWidget(0, 4)
        self.tbl_analysis.setHorizontalHeaderLabels(["الفرع", "إجمالي التبس", "إجمالي التوزيع", "عدد الموظفين المستفيدين"])
        self.tbl_analysis.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.tbl_analysis)

        self.lbl_top10_title = QLabel("أكثر 10 موظفين في الفرع الحالي:")
        lay.addWidget(self.lbl_top10_title)
        self.tbl_top10 = QTableWidget(0, 4)
        self.tbl_top10.setHorizontalHeaderLabels(["الكود", "اسم الموظف", "الوظيفة", "المبلغ"])
        self.tbl_top10.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.tbl_top10)

    # -------- Data --------
    def _canon_branch(self, value: str | None) -> str:
        return normalize_branch_name(str(value or '').strip())

    def _iter_master_branches(self):
        try:
            branches = get_master_branches(self.session_factory)
        except Exception:
            branches = []
        seen = set()
        ordered = []
        for b in branches or []:
            c = self._canon_branch(b)
            if c and c not in seen:
                seen.add(c)
                ordered.append(c)
        return ordered

    def _load_budget_rows_canonical(self, sess, y: int, m: int):
        amt_col = self._budgets_amount_col
        pv_col = self._budgets_point_col
        grouped = {}
        order = []
        try:
            rows = self._fetchall(sess, f"""
                SELECT branch, COALESCE({amt_col},0), COALESCE({pv_col},0)
                FROM tips_branch_budgets
                WHERE year=? AND month=?
                ORDER BY id
            """, (y, m))
        except Exception:
            try:
                rows = self._fetchall(sess, f"""
                    SELECT branch, COALESCE({amt_col},0), COALESCE({pv_col},0)
                    FROM tips_branch_budgets
                    ORDER BY id
                """)
            except Exception:
                rows = []
        for br, amt, pv in rows:
            canon = self._canon_branch(br)
            if not canon:
                continue
            if canon not in grouped:
                grouped[canon] = {
                    'branch': canon,
                    'amount': float(amt or 0),
                    'point_value': float(pv or 0),
                    'raw_names': {str(br or '').strip()} if str(br or '').strip() else set(),
                }
                order.append(canon)
                continue
            rec = grouped[canon]
            raw = str(br or '').strip()
            if raw:
                rec['raw_names'].add(raw)
            cur_amt = float(rec['amount'] or 0)
            cur_pv = float(rec['point_value'] or 0)
            new_amt = float(amt or 0)
            new_pv = float(pv or 0)
            if abs(new_amt) > abs(cur_amt):
                rec['amount'] = new_amt
            if abs(new_pv) > abs(cur_pv):
                rec['point_value'] = new_pv

        final_rows = []
        used = set()
        for b in self._iter_master_branches():
            if b in grouped:
                final_rows.append(grouped[b])
                used.add(b)
            else:
                final_rows.append({'branch': b, 'amount': 0.0, 'point_value': 0.0, 'raw_names': set()})
                used.add(b)
        for b in order:
            if b not in used:
                final_rows.append(grouped[b])
        return final_rows

    def reload_all(self):
        self.reload_branches_budgets()
        self.reload_roles()
        self.reload_branch_list()
        self._setup_employee_completer()
        self._refresh_lock_ui()

    def reload_branch_list(self):
        sess = self._sess()
        if not sess:
            return
        try:
            branches = self._iter_master_branches()
            if not branches:
                fallback = set()
                try:
                    rows = self._fetchall(sess, "SELECT DISTINCT branch FROM tips_branch_budgets WHERE branch IS NOT NULL AND TRIM(branch) != ''")
                    for (b,) in rows:
                        canon = self._canon_branch(b)
                        if canon:
                            fallback.add(canon)
                except Exception:
                    pass
                branches = sorted(fallback)

            self.cmb_branch.clear()
            for b in branches:
                self.cmb_branch.addItem(b)
        finally:
            sess.close()

    def _setup_employee_completer(self):
        sess = self._sess()
        if not sess:
            return
        if not self._table_exists(sess, "employees"):
            sess.close()
            return
        try:
            rows = self._fetchall(sess, f"SELECT {self._emp_name_col} FROM employees WHERE {self._emp_name_col} IS NOT NULL AND TRIM({self._emp_name_col}) != '' ORDER BY {self._emp_name_col}")
            names = [str(r[0]) for r in rows]
            model = QStringListModel(names)
            comp = QCompleter(model, self.ed_emp_name)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            comp.setFilterMode(Qt.MatchContains)
            self.ed_emp_name.setCompleter(comp)
            self.ed_emp_name.editingFinished.connect(self._fill_employee_fields_by_name)
        except Exception:
            pass
        finally:
            sess.close()

    def _fill_employee_fields_by_name(self):
        name = self.ed_emp_name.text().strip()
        if not name:
            return
        sess = self._sess()
        if not sess:
            return
        try:
            cols = [self._emp_code_col, self._emp_name_col, self._emp_branch_col]
            if self._emp_role_col:
                cols.append(self._emp_role_col)
            sel = ", ".join(cols)
            rows = self._fetchall(sess, f"SELECT {sel} FROM employees WHERE {self._emp_name_col} = ? LIMIT 1", (name,))
            if rows:
                row = rows[0]
                code = str(row[0])
                branch = str(row[2])
                role = str(row[3]) if self._emp_role_col and len(row) > 3 else ""
                self.ed_emp_code.setText(code)
                self.ed_emp_role.setText(role)
                # set branch selection if exists
                idx = self.cmb_branch.findText(branch)
                if idx >= 0:
                    self.cmb_branch.setCurrentIndex(idx)
        except Exception:
            pass
        finally:
            sess.close()

    def reload_branches_budgets(self):
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        amt_col = self._budgets_amount_col
        pv_col = self._budgets_point_col
        rows = []
        try:
            rows = self._fetchall(sess, f"""
                SELECT branch, COALESCE({amt_col},0), COALESCE({pv_col},0)
                FROM tips_branch_budgets
                WHERE year=? AND month=?
                ORDER BY branch
            """, (y, m))
        except Exception:
            try:
                rows = self._fetchall(sess, f"""
                    SELECT branch, COALESCE({amt_col},0), COALESCE({pv_col},0)
                    FROM tips_branch_budgets
                    ORDER BY branch
                """)
            except Exception:
                rows = []

        rows = self._load_budget_rows_canonical(sess, y, m)
        self.tbl_budgets.setRowCount(0)
        total_all = 0.0
        for rec in rows:
            br = rec["branch"]
            amt = float(rec.get("amount", 0) or 0)
            pv = float(rec.get("point_value", 0) or 0)
            r = self.tbl_budgets.rowCount()
            self.tbl_budgets.insertRow(r)
            self.tbl_budgets.setItem(r, 0, QTableWidgetItem(str(br or "")))
            self.tbl_budgets.setItem(r, 1, QTableWidgetItem(f"{amt:.2f}"))
            self.tbl_budgets.setItem(r, 2, QTableWidgetItem(f"{pv:.2f}"))
            total_all += amt
        self.lbl_total_all.setText(f"إجمالي التبس (كل الفروع): {total_all:.2f}")
        sess.close()

    def auto_fill_branches(self):
        sess = self._sess()
        if not sess:
            return
        if not self._table_exists(sess, "employees"):
            _msg(self, "تنبيه", "لا يوجد جدول employees.")
            sess.close()
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        try:
            branches = self._iter_master_branches()
            existing_rows = self._fetchall(sess, "SELECT id, branch FROM tips_branch_budgets WHERE year=? AND month=?", (y, m))
            existing_canons = {self._canon_branch(raw_branch) for _, raw_branch in existing_rows if self._canon_branch(raw_branch)}
            for b in branches:
                if b in existing_canons:
                    continue
                # insert with both amount/total_amount safe
                cols = self._table_cols(sess, "tips_branch_budgets")
                # اكتب في العمودين amount/total_amount لو موجودين لتفادي NOT NULL في بعض النسخ
                if "amount" in cols and "total_amount" in cols:
                    sql = f"INSERT INTO tips_branch_budgets(branch,year,month,amount,total_amount,{self._budgets_point_col}) VALUES (?,?,?,?,?,?)"
                    self._exec(sess, sql, (b, y, m, 0.0, 0.0, 0.0))
                elif "amount" in cols:
                    sql = f"INSERT INTO tips_branch_budgets(branch,year,month,amount,{self._budgets_point_col}) VALUES (?,?,?,?,?)"
                    self._exec(sess, sql, (b, y, m, 0.0, 0.0))
                else:
                    sql = f"INSERT INTO tips_branch_budgets(branch,year,month,total_amount,{self._budgets_point_col}) VALUES (?,?,?,?,?)"
                    self._exec(sess, sql, (b, y, m, 0.0, 0.0))
            _msg(self, "تم", "تم إضافة الفروع الموجودة.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر إضافة الفروع.\n{e}")
        finally:
            sess.close()
            self.reload_all()

    def save_branch_budgets(self):
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        amt_col = self._budgets_amount_col
        pv_col = self._budgets_point_col
        try:
            for r in range(self.tbl_budgets.rowCount()):
                br = (self.tbl_budgets.item(r, 0).text() if self.tbl_budgets.item(r,0) else "").strip()
                if not br:
                    continue
                amt = float(self.tbl_budgets.item(r, 1).text() or 0) if self.tbl_budgets.item(r,1) else 0.0
                pv  = float(self.tbl_budgets.item(r, 2).text() or 0) if self.tbl_budgets.item(r,2) else 0.0

                canon = self._canon_branch(br)
                existing = self._fetchall(sess, "SELECT id, branch FROM tips_branch_budgets WHERE year=? AND month=? ORDER BY id", (y, m))
                matching = [(rid, raw_branch) for rid, raw_branch in existing if self._canon_branch(raw_branch) == canon]
                if matching:
                    primary_id = matching[0][0]
                    self._exec(sess, f"UPDATE tips_branch_budgets SET branch=?, {amt_col}=?, {pv_col}=? WHERE id=?", (canon, amt, pv, primary_id))
                    # keep compatibility if other col exists
                    if amt_col != "amount" and "amount" in self._table_cols(sess, "tips_branch_budgets"):
                        self._exec(sess, "UPDATE tips_branch_budgets SET amount=? WHERE id=?", (amt, primary_id))
                    if amt_col != "total_amount" and "total_amount" in self._table_cols(sess, "tips_branch_budgets"):
                        self._exec(sess, "UPDATE tips_branch_budgets SET total_amount=? WHERE id=?", (amt, primary_id))
                    if pv_col != "point_val" and "point_val" in self._table_cols(sess, "tips_branch_budgets"):
                        self._exec(sess, "UPDATE tips_branch_budgets SET point_val=? WHERE id=?", (pv, primary_id))
                    if pv_col != "point_value" and "point_value" in self._table_cols(sess, "tips_branch_budgets"):
                        self._exec(sess, "UPDATE tips_branch_budgets SET point_value=? WHERE id=?", (pv, primary_id))
                    for dup_id, _raw in matching[1:]:
                        self._exec(sess, f"UPDATE tips_branch_budgets SET branch=?, {amt_col}=?, {pv_col}=? WHERE id=?", (canon, 0.0, 0.0, dup_id))
                        if amt_col != "amount" and "amount" in self._table_cols(sess, "tips_branch_budgets"):
                            self._exec(sess, "UPDATE tips_branch_budgets SET amount=? WHERE id=?", (0.0, dup_id))
                        if amt_col != "total_amount" and "total_amount" in self._table_cols(sess, "tips_branch_budgets"):
                            self._exec(sess, "UPDATE tips_branch_budgets SET total_amount=? WHERE id=?", (0.0, dup_id))
                        if pv_col != "point_val" and "point_val" in self._table_cols(sess, "tips_branch_budgets"):
                            self._exec(sess, "UPDATE tips_branch_budgets SET point_val=? WHERE id=?", (0.0, dup_id))
                        if pv_col != "point_value" and "point_value" in self._table_cols(sess, "tips_branch_budgets"):
                            self._exec(sess, "UPDATE tips_branch_budgets SET point_value=? WHERE id=?", (0.0, dup_id))
                else:
                    cols = self._table_cols(sess, "tips_branch_budgets")
                    if "amount" in cols and "total_amount" in cols:
                        self._exec(sess, "INSERT INTO tips_branch_budgets(branch,year,month,amount,total_amount,point_value,point_val) VALUES (?,?,?,?,?,?,?)",
                                   (br, y, m, amt, amt, pv, pv))
                    elif "amount" in cols:
                        self._exec(sess, "INSERT INTO tips_branch_budgets(branch,year,month,amount,point_value,point_val) VALUES (?,?,?,?,?,?)",
                                   (br, y, m, amt, pv, pv))
                    else:
                        self._exec(sess, "INSERT INTO tips_branch_budgets(branch,year,month,total_amount,point_value,point_val) VALUES (?,?,?,?,?,?)",
                                   (br, y, m, amt, pv, pv))
            _msg(self, "تم", "تم حفظ أرصدة الفروع.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر الحفظ.\n{e}")
        finally:
            sess.close()
            self.reload_branches_budgets()
            self.reload_branch_list()

    def reload_roles(self):
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        rows = []
        try:
            rows = self._fetchall(sess, "SELECT role, COALESCE(points,0) FROM tips_role_point_settings WHERE year=? AND month=? ORDER BY role", (y, m))
        except Exception:
            rows = self._fetchall(sess, "SELECT role, COALESCE(points,0) FROM tips_role_point_settings ORDER BY role")

        self.tbl_roles.setRowCount(0)
        for role, pts in rows:
            r = self.tbl_roles.rowCount()
            self.tbl_roles.insertRow(r)
            self.tbl_roles.setItem(r, 0, QTableWidgetItem(str(role or "")))
            self.tbl_roles.setItem(r, 1, QTableWidgetItem(str(int(pts or 0))))
        sess.close()

    def auto_fill_roles(self):
        sess = self._sess()
        if not sess:
            return
        if not self._table_exists(sess, "employees") or not self._emp_role_col:
            _msg(self, "تنبيه", "تعذر تحديد عمود الوظيفة في employees.")
            sess.close()
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        try:
            rows = self._fetchall(sess, f"SELECT DISTINCT {self._emp_role_col} FROM employees WHERE {self._emp_role_col} IS NOT NULL AND TRIM({self._emp_role_col}) != ''")
            roles = [str(r[0]) for r in rows]
            for role in roles:
                exist = self._fetchall(sess, "SELECT id FROM tips_role_point_settings WHERE role=? AND year=? AND month=? LIMIT 1", (role, y, m))
                if exist:
                    continue
                self._exec(sess, "INSERT INTO tips_role_point_settings(role,year,month,points) VALUES (?,?,?,?)", (role, y, m, 0))
            _msg(self, "تم", "تم إضافة الوظائف الموجودة.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر إضافة الوظائف.\n{e}")
        finally:
            sess.close()
            self.reload_roles()

    def save_role_points(self):
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        try:
            for r in range(self.tbl_roles.rowCount()):
                role = (self.tbl_roles.item(r,0).text() if self.tbl_roles.item(r,0) else "").strip()
                if not role:
                    continue
                pts = int(float(self.tbl_roles.item(r,1).text() or 0)) if self.tbl_roles.item(r,1) else 0
                exist = self._fetchall(sess, "SELECT id FROM tips_role_point_settings WHERE role=? AND year=? AND month=? LIMIT 1", (role, y, m))
                if exist:
                    self._exec(sess, "UPDATE tips_role_point_settings SET points=? WHERE id=?", (pts, exist[0][0]))
                else:
                    self._exec(sess, "INSERT INTO tips_role_point_settings(role,year,month,points) VALUES (?,?,?,?)", (role, y, m, pts))
            _msg(self, "تم", "تم حفظ نقاط الوظائف.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر الحفظ.\n{e}")
        finally:
            sess.close()
            self.reload_roles()

    def add_selected_employee_to_table(self):
        code = self.ed_emp_code.text().strip()
        name = self.ed_emp_name.text().strip()
        role = self.ed_emp_role.text().strip()
        if not code or not name:
            _msg(self, "تنبيه", "اكتب/اختر اسم الموظف أولاً.")
            return
        work_days = int(self.ed_work_days.value())
        use_days = 1 if self.chk_use_days.isChecked() else 0

        r = self.tbl_dist.rowCount()
        self.tbl_dist.insertRow(r)
        self.tbl_dist.setItem(r, 0, QTableWidgetItem(code))
        self.tbl_dist.setItem(r, 1, QTableWidgetItem(name))
        self.tbl_dist.setItem(r, 2, QTableWidgetItem(role))
        self.tbl_dist.setItem(r, 3, QTableWidgetItem("0"))  # points filled on calc
        self.tbl_dist.setItem(r, 4, QTableWidgetItem("0.00"))  # point value filled
        self.tbl_dist.setItem(r, 5, QTableWidgetItem(str(work_days)))
        self.tbl_dist.setItem(r, 6, QTableWidgetItem("نعم" if use_days else "لا"))
        self.tbl_dist.setItem(r, 7, QTableWidgetItem("0.00"))  # advance editable
        self.tbl_dist.setItem(r, 8, QTableWidgetItem("0.00"))  # amount

    def _get_branch_budget(self, sess, branch: str, y: int, m: int) -> Tuple[float, float]:
        amt_col = self._budgets_amount_col
        pv_col = self._budgets_point_col
        try:
            rows = self._load_budget_rows_canonical(sess, y, m)
            canon = self._canon_branch(branch)
            for rec in rows:
                if rec["branch"] == canon:
                    return float(rec.get("amount", 0) or 0), float(rec.get("point_value", 0) or 0)
        except Exception:
            pass
        return 0.0, 0.0

    def calc_distribution(self):
        sess = self._sess()
        if not sess:
            return
        branch = self.cmb_branch.currentText().strip()
        if not branch:
            _msg(self, "تنبيه", "اختر الفرع أولاً.")
            sess.close()
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())

        total_amount, point_value = self._get_branch_budget(sess, branch, y, m)
        self.lbl_branch_total.setText(f"إجمالي التبس للفرع: {total_amount:.2f}   |   قيمة البنط: {point_value:.2f}")

        role_pts: Dict[str, int] = {}
        try:
            rows = self._fetchall(sess, "SELECT role, COALESCE(points,0) FROM tips_role_point_settings WHERE year=? AND month=?", (y, m))
            role_pts = {str(r): int(p or 0) for r, p in rows}
        except Exception:
            role_pts = {}

        advances: Dict[str, float] = {}
        workdays: Dict[str, int] = {}
        try:
            rows = self._fetchall(sess, "SELECT employee_code, COALESCE(advance_amount,0) FROM tips_employee_advances WHERE year=? AND month=?", (y, m))
            advances = {str(c): float(a or 0) for c, a in rows}
        except Exception:
            advances = {}
        try:
            rows = self._fetchall(sess, "SELECT employee_code, COALESCE(work_days,0) FROM tips_employee_workdays WHERE year=? AND month=?", (y, m))
            workdays = {str(c): int(d or 0) for c, d in rows}
        except Exception:
            workdays = {}

        # If table empty, load all employees in branch
        if self.tbl_dist.rowCount() == 0:
            if not self._table_exists(sess, "employees"):
                sess.close()
                return
            cols = [self._emp_code_col, self._emp_name_col]
            if self._emp_role_col:
                cols.append(self._emp_role_col)
            sel = ", ".join(cols)
            rows = self._fetchall(sess, f"SELECT {sel} FROM employees WHERE {self._emp_branch_col}=? ORDER BY {self._emp_name_col}", (branch,))
            for row in rows:
                code = str(row[0]); name = str(row[1]); role = str(row[2]) if self._emp_role_col and len(row)>2 else ""
                self.ed_emp_name.setText(name)
                self.ed_emp_code.setText(code)
                self.ed_emp_role.setText(role)
                self.ed_work_days.setValue(int(workdays.get(code, 0)))
                self.add_selected_employee_to_table()

        # Fill calculations
        for r in range(self.tbl_dist.rowCount()):
            code = (self.tbl_dist.item(r,0).text() if self.tbl_dist.item(r,0) else "").strip()
            role = (self.tbl_dist.item(r,2).text() if self.tbl_dist.item(r,2) else "").strip()
            pts = int(role_pts.get(role, 0))
            self.tbl_dist.setItem(r, 3, QTableWidgetItem(str(pts)))
            self.tbl_dist.setItem(r, 4, QTableWidgetItem(f"{point_value:.2f}"))

            wd = 0
            try:
                wd = int(self.tbl_dist.item(r,5).text() or 0) if self.tbl_dist.item(r,5) else 0
            except Exception:
                wd = 0

            use_days = (self.tbl_dist.item(r,6).text() if self.tbl_dist.item(r,6) else "لا").strip() == "نعم"
            adv = float(advances.get(code, 0.0))
            # allow user edit advance column; read from table if present
            try:
                if self.tbl_dist.item(r,7):
                    adv = float(self.tbl_dist.item(r,7).text() or 0)
            except Exception:
                pass

            base = pts * point_value
            if use_days and wd > 0:
                base = base * (wd / 30.0)

            amount = base - adv
            self.tbl_dist.setItem(r, 7, QTableWidgetItem(f"{adv:.2f}"))
            self.tbl_dist.setItem(r, 8, QTableWidgetItem(f"{amount:.2f}"))

        sess.close()

    def save_advances_from_table(self):
        # prevent edits when month is locked
        b, y, m = self._lock_key()
        if b and self._is_month_locked(b, y, m):
            _msg(self, "مقفول", "هذا الشهر مقفول للتبس. افتح الشهر للتعديل.")
            return
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        try:
            for r in range(self.tbl_dist.rowCount()):
                code = (self.tbl_dist.item(r,0).text() if self.tbl_dist.item(r,0) else "").strip()
                if not code:
                    continue
                try:
                    adv = float(self.tbl_dist.item(r,7).text() or 0) if self.tbl_dist.item(r,7) else 0.0
                except Exception:
                    adv = 0.0
                exist = self._fetchall(sess, "SELECT id FROM tips_employee_advances WHERE employee_code=? AND year=? AND month=? LIMIT 1", (code, y, m))
                if exist:
                    self._exec(sess, "UPDATE tips_employee_advances SET advance_amount=? WHERE id=?", (adv, exist[0][0]))
                else:
                    self._exec(sess, "INSERT INTO tips_employee_advances(employee_code,year,month,advance_amount) VALUES (?,?,?,?)", (code, y, m, adv))
            _msg(self, "تم", "تم حفظ سلف التبس.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر حفظ السلف.\n{e}")
        finally:
            sess.close()

    def save_workdays_from_table(self):
        b, y, m = self._lock_key()
        if b and self._is_month_locked(b, y, m):
            _msg(self, "مقفول", "هذا الشهر مقفول للتبس. افتح الشهر للتعديل.")
            return
        sess = self._sess()
        if not sess:
            return
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        try:
            for r in range(self.tbl_dist.rowCount()):
                code = (self.tbl_dist.item(r,0).text() if self.tbl_dist.item(r,0) else "").strip()
                if not code:
                    continue
                try:
                    wd = int(float(self.tbl_dist.item(r,5).text() or 0)) if self.tbl_dist.item(r,5) else 0
                except Exception:
                    wd = 0
                exist = self._fetchall(sess, "SELECT id FROM tips_employee_workdays WHERE employee_code=? AND year=? AND month=? LIMIT 1", (code, y, m))
                if exist:
                    self._exec(sess, "UPDATE tips_employee_workdays SET work_days=? WHERE id=?", (wd, exist[0][0]))
                else:
                    self._exec(sess, "INSERT INTO tips_employee_workdays(employee_code,year,month,work_days) VALUES (?,?,?,?)", (code, y, m, wd))
            _msg(self, "تم", "تم حفظ أيام العمل.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر حفظ أيام العمل.\n{e}")
        finally:
            sess.close()

    # -------- Distribution Excel / Print --------
    def export_distribution_to_excel(self):
        path = self._save_xlsx_dialog(
            f"tips_distribution_{self.cmb_branch.currentText()}_{self.sp_year.value()}_{self.sp_month.value():02d}.xlsx"
        )
        if not path:
            return
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "التوزيع"

            headers = []
            for c in range(self.tbl_dist.columnCount()):
                it = self.tbl_dist.horizontalHeaderItem(c)
                headers.append(it.text() if it else f"C{c}")
            ws.append(headers)

            for r in range(self.tbl_dist.rowCount()):
                row = []
                for c in range(self.tbl_dist.columnCount()):
                    it = self.tbl_dist.item(r, c)
                    row.append(it.text().strip() if it else "")
                ws.append(row)

            wb.save(path)
            _msg(self, "تم", "تم تصدير التوزيع إلى Excel.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر التصدير.\n{e}")

    def import_distribution_from_excel(self):
        path = self._open_xlsx_dialog()
        if not path:
            return
        try:
            wb = load_workbook(path)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if len(rows) < 2:
                _msg(self, "تنبيه", "الملف لا يحتوي بيانات كافية.")
                return

            # clear
            self.tbl_dist.setRowCount(0)
            for r in rows[1:]:
                if not any(v is not None and str(v).strip() for v in r):
                    continue
                rr = self.tbl_dist.rowCount()
                self.tbl_dist.insertRow(rr)
                for c in range(min(len(r), self.tbl_dist.columnCount())):
                    self.tbl_dist.setItem(rr, c, QTableWidgetItem("" if r[c] is None else str(r[c])))

            _msg(self, "تم", "تم استيراد البيانات إلى الجدول. الآن اضغط (حفظ سلف التبس) لحفظها.")
        except Exception as e:
            _msg(self, "خطأ", f"تعذر الاستيراد.\n{e}")

    def print_distribution(self):
        # print the table widget as it appears
        self._print_widget(self.tbl_dist, "طباعة توزيع التبس")

    # -------- Lock / Unlock month --------
    def lock_current_month(self):
        branch, year, month = self._lock_key()
        if not branch:
            _msg(self, "تنبيه", "اختر الفرع أولاً.")
            return
        self._set_month_locked(branch, year, month, True)
        self._refresh_lock_ui()
        _msg(self, "تم", "تم قفل شهر التبس لهذا الفرع.")

    def unlock_current_month(self):
        branch, year, month = self._lock_key()
        if not branch:
            _msg(self, "تنبيه", "اختر الفرع أولاً.")
            return
        self._set_month_locked(branch, year, month, False)
        self._refresh_lock_ui()
        _msg(self, "تم", "تم فتح شهر التبس لهذا الفرع.")


    # -------- Excel / Print helpers --------
    def _save_xlsx_dialog(self, default_name: str) -> str:
        path, _ = QFileDialog.getSaveFileName(self, "حفظ Excel", default_name, "Excel (*.xlsx)")
        return path or ""

    def _open_xlsx_dialog(self) -> str:
        path, _ = QFileDialog.getOpenFileName(self, "اختيار ملف Excel", "", "Excel (*.xlsx)")
        return path or ""

    def _print_widget(self, widget: QWidget, title: str = "طباعة"):
        return unified_print_widget(self, widget, title)

    # -------- Budgets Excel --------
    def export_budgets_excel(self):
        return unified_export_table_to_excel(self, self.tbl_budgets, default_filename=f"tips_budgets_{self.sp_year.value()}_{self.sp_month.value():02d}.xlsx", sheet_name='Budgets', title='أرصدة الفروع')

    def import_budgets_excel(self):
        path = self._open_xlsx_dialog()
        if not path:
            return
        try:
            wb = load_workbook(path)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                return
            # skip header
            data = rows[1:] if len(rows) > 1 else []
            self.tbl_budgets.setRowCount(0)
            for row in data:
                if not row or not row[0]:
                    continue
                r = self.tbl_budgets.rowCount()
                self.tbl_budgets.insertRow(r)
                self.tbl_budgets.setItem(r, 0, QTableWidgetItem(str(row[0])))
                self.tbl_budgets.setItem(r, 1, QTableWidgetItem(str(row[1] if row[1] is not None else 0)))
                self.tbl_budgets.setItem(r, 2, QTableWidgetItem(str(row[2] if row[2] is not None else 0)))
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر استيراد Excel.\n{e}")

    # -------- Roles Excel --------
    def export_roles_excel(self):
        return unified_export_table_to_excel(self, self.tbl_roles, default_filename=f"tips_roles_{self.sp_year.value()}_{self.sp_month.value():02d}.xlsx", sheet_name='Roles', title='نقاط الوظائف')

    def import_roles_excel(self):
        path = self._open_xlsx_dialog()
        if not path:
            return
        try:
            wb = load_workbook(path)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            data = rows[1:] if len(rows) > 1 else []
            self.tbl_roles.setRowCount(0)
            for row in data:
                if not row or not row[0]:
                    continue
                r = self.tbl_roles.rowCount()
                self.tbl_roles.insertRow(r)
                self.tbl_roles.setItem(r, 0, QTableWidgetItem(str(row[0])))
                self.tbl_roles.setItem(r, 1, QTableWidgetItem(str(int(float(row[1] or 0)))))
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر استيراد Excel.\n{e}")

    # -------- Distribution Excel --------
    def export_distribution_excel(self):
        return unified_export_table_to_excel(self, self.tbl_dist, default_filename=f"tips_distribution_{self.sp_year.value()}_{self.sp_month.value():02d}.xlsx", sheet_name='Distribution', title='توزيع التبس')

    def import_distribution_excel(self):
        path = self._open_xlsx_dialog()
        if not path:
            return
        try:
            wb = load_workbook(path)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if len(rows) < 2:
                return
            headers = list(rows[0])
            data = rows[1:]
            # we won't rely on header exact match; load columns by position
            self.tbl_dist.setRowCount(0)
            for row in data:
                if not row:
                    continue
                r=self.tbl_dist.rowCount()
                self.tbl_dist.insertRow(r)
                for c in range(min(len(row), self.tbl_dist.columnCount())):
                    self.tbl_dist.setItem(r,c,QTableWidgetItem(str(row[c] if row[c] is not None else "")))
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر استيراد Excel.\n{e}")

    def _employee_active_sql(self) -> str:
        if "is_active" in getattr(self, "_emp_cols", []):
            return "COALESCE(is_active, 1) = 1"
        return "1=1"

    def _analysis_rows(self, sess, y: int, m: int):
        rows_out = []
        if not self._table_exists(sess, "employees"):
            return rows_out

        role_pts = {}
        try:
            rows = self._fetchall(sess, "SELECT role, COALESCE(points,0) FROM tips_role_point_settings WHERE year=? AND month=?", (y, m))
            role_pts = {str(r or "").strip(): int(float(p or 0)) for r, p in rows}
        except Exception:
            role_pts = {}

        advances = {}
        try:
            rows = self._fetchall(sess, "SELECT employee_code, COALESCE(advance_amount,0) FROM tips_employee_advances WHERE year=? AND month=?", (y, m))
            advances = {str(c or "").strip(): float(a or 0) for c, a in rows}
        except Exception:
            advances = {}

        workdays = {}
        try:
            rows = self._fetchall(sess, "SELECT employee_code, COALESCE(work_days,0) FROM tips_employee_workdays WHERE year=? AND month=?", (y, m))
            workdays = {str(c or "").strip(): int(float(d or 0)) for c, d in rows}
        except Exception:
            workdays = {}

        budget_rows = self._load_budget_rows_canonical(sess, y, m)
        budget_map = {rec["branch"]: float(rec.get("amount", 0) or 0) for rec in budget_rows}
        point_value_map = {rec["branch"]: float(rec.get("point_value", 0) or 0) for rec in budget_rows}

        cols = [self._emp_code_col, self._emp_name_col, self._emp_branch_col]
        if self._emp_role_col:
            cols.append(self._emp_role_col)
        sel = ", ".join(cols)
        sql = f"SELECT {sel} FROM employees WHERE {self._employee_active_sql()} AND {self._emp_branch_col} IS NOT NULL AND TRIM({self._emp_branch_col}) != '' ORDER BY {self._emp_branch_col}, {self._emp_name_col}"
        emp_rows = self._fetchall(sess, sql)

        for row in emp_rows:
            code = str(row[0] or "").strip()
            name = str(row[1] or "").strip()
            branch = self._canon_branch(row[2])
            role = str(row[3] or "").strip() if self._emp_role_col and len(row) > 3 else ""
            points = int(role_pts.get(role, 0))
            point_value = float(point_value_map.get(branch, 0.0))
            work_days = int(workdays.get(code, 0))
            advance = float(advances.get(code, 0.0))
            base = float(points) * point_value
            if work_days > 0:
                base = base * (work_days / 30.0)
            amount = base - advance
            rows_out.append({
                "code": code,
                "name": name,
                "branch": branch,
                "role": role,
                "points": points,
                "point_value": point_value,
                "work_days": work_days,
                "advance": advance,
                "base": base,
                "amount": amount,
                "branch_budget": float(budget_map.get(branch, 0.0)),
            })
        return rows_out

    def _collect_analysis_snapshot(self):
        y, m = int(self.sp_year.value()), int(self.sp_month.value())
        scope_text = f"الشهر {m:02d}/{y}"
        sess = self._sess()
        if not sess:
            return {
                "scope_text": scope_text,
                "total_budget": "0.00",
                "total_paid": "0.00",
                "best_branch": "-",
                "best_employee": "-",
                "branch_budget_pairs": [],
                "branch_paid_pairs": [],
                "summary_rows": [],
                "top_employee_rows": [],
                "top6_paid": [],
            }
        cols = self._table_cols(sess, "tips_branch_budgets")
        amt_col = "total_amount" if "total_amount" in cols else ("amount" if "amount" in cols else self._budgets_amount_col)
        buds = self._load_budget_rows_canonical(sess, y, m)
        bud_map = {rec["branch"]: float(rec.get("amount", 0) or 0) for rec in buds}
        payout_map = {}
        emp_count_map = {}
        top_employees = []
        selected_branch = self.cmb_dist_branch.currentText().strip() if hasattr(self, 'cmb_dist_branch') and self.cmb_dist_branch.currentText().strip() else self.cmb_branch.currentText().strip()
        for r in range(self.tbl_dist.rowCount()):
            code = self.tbl_dist.item(r, 0).text() if self.tbl_dist.item(r, 0) else ""
            name = self.tbl_dist.item(r, 1).text() if self.tbl_dist.item(r, 1) else ""
            role = self.tbl_dist.item(r, 2).text() if self.tbl_dist.item(r, 2) else ""
            try:
                amount = float(self.tbl_dist.item(r, 8).text() or 0) if self.tbl_dist.item(r, 8) else 0.0
            except Exception:
                amount = 0.0
            branch = selected_branch or "-"
            payout_map[branch] = payout_map.get(branch, 0.0) + amount
            emp_count_map[branch] = emp_count_map.get(branch, 0) + 1
            top_employees.append((code, name, role, f"{amount:.2f}"))
        total_all = sum(bud_map.values())
        total_paid = sum(payout_map.values())
        best_branch = max(bud_map.items(), key=lambda x: x[1])[0] if bud_map else "-"
        best_employee = max(top_employees, key=lambda x: float(x[3]))[1] if top_employees else "-"
        all_branches = sorted(set(list(bud_map.keys()) + list(payout_map.keys())))
        summary_rows = []
        for br in all_branches:
            summary_rows.append((br, f"{bud_map.get(br, 0.0):.2f}", f"{payout_map.get(br, 0.0):.2f}", str(emp_count_map.get(br, 0))))
        top_employees_sorted = sorted(top_employees, key=lambda x: float(x[3]), reverse=True)[:10]
        top6_paid = sorted([(b, v) for b, v in payout_map.items()], key=lambda x: x[1], reverse=True)[:6]
        sess.close()
        return {
            "scope_text": scope_text,
            "total_budget": f"{total_all:.2f}",
            "total_paid": f"{total_paid:.2f}",
            "best_branch": best_branch,
            "best_employee": best_employee,
            "branch_budget_pairs": sorted([(b, v) for b, v in bud_map.items()], key=lambda x: x[1], reverse=True)[:6],
            "branch_paid_pairs": sorted([(b, v) for b, v in payout_map.items()], key=lambda x: x[1], reverse=True)[:6],
            "summary_rows": summary_rows,
            "top_employee_rows": top_employees_sorted,
            "top6_paid": top6_paid,
        }

    def open_analysis_dialog(self):
        try:
            snap = self._collect_analysis_snapshot()
            TipsAnalyticsDialog(snap, self).exec()
        except Exception as e:
            _msg(self, "خطأ", f"تعذر فتح شاشة التحليل.\n{e}")

    def refresh_analysis(self):
        try:
            snap = self._collect_analysis_snapshot()
            self.analysis_kpis["total_budget"].setText(str(snap.get("total_budget", "-")))
            self.analysis_kpis["total_paid"].setText(str(snap.get("total_paid", "-")))
            self.analysis_kpis["best_branch"].setText(str(snap.get("best_branch", "-")))
            self.analysis_kpis["best_employee"].setText(str(snap.get("best_employee", "-")))
            if hasattr(self, "chart3d"):
                self.chart3d.set_data(snap.get("top6_paid", []))
            self.tbl_analysis.setRowCount(0)
            for row in snap.get("summary_rows", []):
                r = self.tbl_analysis.rowCount()
                self.tbl_analysis.insertRow(r)
                for c, val in enumerate(row):
                    self.tbl_analysis.setItem(r, c, QTableWidgetItem(str(val)))
            if hasattr(self, "tbl_top10"):
                self.tbl_top10.setRowCount(0)
                for row in snap.get("top_employee_rows", []):
                    rr = self.tbl_top10.rowCount()
                    self.tbl_top10.insertRow(rr)
                    for c, val in enumerate(row):
                        self.tbl_top10.setItem(rr, c, QTableWidgetItem(str(val)))
        except Exception as e:
            _msg(self, "تنبيه", f"تعذر تحديث التحليل.\n{e}")
