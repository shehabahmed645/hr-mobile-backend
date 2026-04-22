from __future__ import annotations
from dataclasses import dataclass
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from PySide6.QtCore import Qt, QSize, QMargins, QRectF, QMarginsF, QRect
from PySide6.QtGui import QFont, QPainter, QPixmap, QPageSize, QPageLayout, QPdfWriter, QColor, QBrush, QPen
from PySide6.QtWidgets import (
    QWidget, QDialog, QTextEdit, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton,
    QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView, QGroupBox, QFrame, QTabWidget,
    QScrollArea, QCheckBox, QGraphicsDropShadowEffect, QSizePolicy, QListWidget, QListWidgetItem, QLineEdit
)
# QtCharts (ships with PySide6; no external pip deps; stable and fast on Windows)
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis,
    QValueAxis, QLineSeries, QPieSeries, QAbstractBarSeries
)
from sqlalchemy import select, func, or_, case
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from export_engine import export_widget_to_pdf as unified_export_widget_to_pdf, export_widget_to_image as unified_export_widget_to_image, export_tables_bundle_to_excel as unified_export_tables_bundle_to_excel
from models import PayrollRun, PayrollLine, Employee, Advance, CarriedLoan, CarriedLoanInstallment, EmployeeStatusHistory
from services import get_master_branches, normalize_branch_name, pick_effective_branch_name
def _fmt_money(x: float) -> str:
    try:
        return f"{float(x):,.2f}"
    except Exception:
        return str(x)
def _fmt_pct(part: float, whole: float) -> str:
    try:
        part = float(part or 0.0)
        whole = float(whole or 0.0)
        return f"{(part / whole * 100.0):.2f}%" if whole else "0.00%"
    except Exception:
        return "0.00%"
def _fmt_short_money(x: float) -> str:
    try:
        x = float(x or 0.0)
        ax = abs(x)
        if ax >= 1_000_000:
            return f"{x / 1_000_000:.2f}M"
        if ax >= 1_000:
            return f"{x / 1_000:.1f}K"
        return f"{x:.0f}"
    except Exception:
        return str(x)
@dataclass
class MetricRow:
    key: str
    a: float
    b: float
    @property
    def delta(self) -> float:
        return float(self.b or 0.0) - float(self.a or 0.0)
    @property
    def pct(self) -> float:
        a = float(self.a or 0.0)
        if a == 0:
            return 0.0 if float(self.b or 0.0) == 0 else 100.0
        return (self.delta / a) * 100.0
class _BranchMultiSelectDialog(QDialog):
    def __init__(self, parent, title: str, branches, selected=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 560)
        self._all = list(branches or [])
        self._selected = set(selected or [])
        root = QVBoxLayout(self)
        # Header row (search + count)
        head = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("بحث عن فرع...")
        self._count_lbl = QLabel("0 محدد")
        self._count_lbl.setStyleSheet("color:#64748b;")
        head.addWidget(self._search, 1)
        head.addWidget(self._count_lbl)
        root.addLayout(head)
        # List
        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        root.addWidget(self._list, 1)
        # Buttons
        btn_row = QHBoxLayout()
        btn_all = QPushButton("تحديد الكل")
        btn_none = QPushButton("إلغاء الكل")
        btn_ok = QPushButton("اعتماد")
        btn_cancel = QPushButton("إلغاء")
        btn_ok.setObjectName("primaryBtn")
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        root.addLayout(btn_row)
        # Signals
        self._search.textChanged.connect(self._apply_filter)
        btn_all.clicked.connect(self._check_all)
        btn_none.clicked.connect(self._uncheck_all)
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        # Build list
        self._rebuild()
    def _rebuild(self):
        self._list.clear()
        for br in self._all:
            item = QListWidgetItem(str(br))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if br in self._selected else Qt.Unchecked)
            self._list.addItem(item)
        self._update_count()
    def _apply_filter(self, text):
        t = (text or "").strip().lower()
        for i in range(self._list.count()):
            it = self._list.item(i)
            it.setHidden(t not in it.text().lower())
    def _update_count(self):
        cnt = 0
        for i in range(self._list.count()):
            if self._list.item(i).checkState() == Qt.Checked:
                cnt += 1
        self._count_lbl.setText(f"{cnt} محدد")
    def _check_all(self):
        for i in range(self._list.count()):
            it = self._list.item(i)
            if not it.isHidden():
                it.setCheckState(Qt.Checked)
        self._update_count()
    def _uncheck_all(self):
        for i in range(self._list.count()):
            it = self._list.item(i)
            if not it.isHidden():
                it.setCheckState(Qt.Unchecked)
        self._update_count()
    def selected_branches(self):
        out = []
        for i in range(self._list.count()):
            it = self._list.item(i)
            if it.checkState() == Qt.Checked:
                out.append(it.text())
        return out
class PayrollAnalyticsTab(QWidget):
    def _short_chart_label(self, text: str, max_len: int = 14) -> str:
        t = str(text or "").strip()
        if len(t) <= max_len:
            return t
        return t[:max_len].rstrip() + "..."
    def _wrap_chart_label(self, text: str, max_len: int = 12, max_lines: int = 2) -> str:
        t = str(text or '').strip()
        if not t:
            return t
        words = t.split()
        if len(words) <= 1 and len(t) <= max_len:
            return t
        lines, current = [], ""
        for w in words:
            candidate = (current + " " + w).strip()
            if len(candidate) <= max_len:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = w
                if len(lines) >= max_lines - 1:
                    break
        if current and len(lines) < max_lines:
            lines.append(current)
        out = "\n".join(lines).strip()
        if len(t) > len(out.replace("\n", " ")):
            if not out.endswith("..."):
                out = out.rstrip(".") + "..."
        return out
    def _normalize_chart_labels(self, labels):
        raw = [str(x or '').strip() for x in labels]
        out = []
        for t in raw:
            short = self._short_chart_label(t, 18)
            wrapped = self._wrap_chart_label(short, 10, 2)
            out.append(wrapped)
        return out
    def _toggle_chart_mode(self):
        self._chart_mode = "horizontal" if self._chart_mode == "vertical" else "vertical"
        try:
            self.run_analysis()
        except Exception:
            try:
                self.refresh_analysis()
            except Exception:
                pass
    _CHART_BG = QColor("#0b3954")
    _CHART_BG_2 = QColor("#0f4c6e")
    _CHART_BORDER = QColor("#156f86")
    _CHART_TEXT = QColor("#f8fafc")
    _CHART_MUTED = QColor("#cbd5e1")
    _CHART_ACCENT_1 = QColor("#d7e65b")
    _CHART_ACCENT_2 = QColor("#2dd4bf")
    _CHART_ACCENT_3 = QColor("#38bdf8")
    _CHART_ACCENT_4 = QColor("#f59e0b")
    _CARD_SHADOW = QColor(15, 23, 42, 40)
    """تحليل المرتبات (مقارنة شهرين + تحليل سنة) — قراءة فقط.
    ✅ بدون Matplotlib / بدون OpenGL / بدون مكتبات خارجية.
    ✅ رسومات بشكل "3D-like" (تدرج + ظل) مستقرة على ويندوز.
    """
    def __init__(self, session_factory):
        super().__init__()
        self.session_factory = session_factory
        # analytics caches (read-only)
        self._cache_totals: Dict[Tuple[str, str, str], Dict[str, float]] = {}
        self._cache_branch_deltas: Dict[Tuple[str, str, str], List[Tuple[str, float, float]]] = {}
        self._font = QFont("Tahoma", 9)
        self._title_font = QFont("Tahoma", 10)
        self._title_font.setBold(True)
        self._selected_months_a: List[str] = []
        self._selected_months_b: List[str] = []
        self._chart_mode: str = 'vertical'
        self._included_branches: List[str] = []
        self._excluded_branches: List[str] = []
        self._adv_period_note = "اختر شهور الفترة 1 والفترة 2 من داخل كل تبويب ثم اضغط تحديث التحليل."
        self._build()
        self._apply_visual_phase2()
        self._load_choices()
        self._on_mode_changed()
    # ---------------- UI ----------------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        self._analytics_header_style = """
            QFrame#analyticsHeader{background:#f8fbff;border:1px solid #dbe7f3;border-radius:14px;}
            QLabel{color:#0f172a;font-size:10.5pt;}
            QComboBox{min-height:34px;padding:4px 12px;border:1px solid #cbd5e1;border-radius:10px;background:#ffffff;}
            QPushButton{min-height:34px;padding:6px 14px;border:1px solid #cbd5e1;border-radius:10px;background:#ffffff;font-size:10.5pt;}
            QPushButton#primaryBtn{background:#0f766e;color:#ffffff;border-color:#0f766e;font-weight:700;}
            QLabel#hintLbl{color:#64748b;font-size:10pt;}
        """
        header = QFrame()
        header.setObjectName("analyticsHeader")
        header.setStyleSheet(self._analytics_header_style)
        header_root = QVBoxLayout(header)
        header_root.setContentsMargins(12, 12, 12, 12)
        header_root.setSpacing(10)
        row1 = QHBoxLayout(); row1.setSpacing(8)
        row2 = QHBoxLayout(); row2.setSpacing(8)
        self.lbl_mode = QLabel("نوع التحليل:")
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["شهر واحد", "مقارنة شهرين", "عدة شهور", "تحليل سنة كاملة"])
        self.cmb_mode.setMinimumWidth(150)
        self.lbl_year = QLabel("السنة:")
        self.cmb_year = QComboBox(); self.cmb_year.setMinimumWidth(110)
        self.lbl_month_a = QLabel("الشهر:")
        self.cmb_month_a = QComboBox(); self.cmb_month_a.setMinimumWidth(170)
        self.lbl_month_a_to = QLabel("إلى:")
        self.cmb_month_a_to = QComboBox(); self.cmb_month_a_to.setMinimumWidth(170)
        self.lbl_month_b = QLabel("الشهر 2:")
        self.cmb_month_b = QComboBox(); self.cmb_month_b.setMinimumWidth(170)
        self.lbl_month_b_to = QLabel("إلى 2:")
        self.cmb_month_b_to = QComboBox(); self.cmb_month_b_to.setMinimumWidth(170)
        self.lbl_branch = QLabel("الفرع:")
        self.cmb_branch = QComboBox(); self.cmb_branch.setMinimumWidth(150)
        self.lbl_category = QLabel("الفئة:")
        self.cmb_category = QComboBox()
        self.cmb_category.addItems(["الكل", "عادي", "طيارين"])
        self.cmb_category.setMinimumWidth(110)
        self.btn_pick_months_a = QPushButton("اختيار شهور الفترة")
        self.btn_pick_months_b = QPushButton("اختيار شهور المقارنة")
        self.btn_include_branches = QPushButton("فروع محددة")
        self.btn_exclude_branches = QPushButton("استثناء فروع")
        self.btn_reset_branch_scope = QPushButton("مسح النطاق")
        self.btn_pick_months_a.setVisible(False)
        self.btn_pick_months_b.setVisible(False)
        self.btn_analyze = QPushButton("تحديث التحليل")
        self.btn_analyze.setObjectName("primaryBtn")
        self.btn_reason = QPushButton("سبب الزيادة")
        self.btn_export_png = QPushButton("تصدير PNG")
        self.btn_export_pdf = QPushButton("تصدير PDF")
        self.btn_export_excel = QPushButton("تصدير Excel")
        self.btn_full_current = QPushButton("فتح الحالي كامل")
        self.btn_full_advanced = QPushButton("فتح المطور كامل")
        self.btn_trend = QPushButton("📈 تحليل الاتجاه")
        row1.addWidget(self.lbl_mode)
        row1.addWidget(self.cmb_mode)
        row1.addWidget(self.lbl_year)
        row1.addWidget(self.cmb_year)
        row1.addWidget(self.lbl_month_a)
        row1.addWidget(self.cmb_month_a)
        row1.addWidget(self.lbl_month_a_to)
        row1.addWidget(self.cmb_month_a_to)
        row1.addWidget(self.lbl_month_b)
        row1.addWidget(self.cmb_month_b)
        row1.addWidget(self.lbl_month_b_to)
        row1.addWidget(self.cmb_month_b_to)
        row1.addWidget(self.lbl_branch)
        row1.addWidget(self.cmb_branch)
        row1.addWidget(self.lbl_category)
        row1.addWidget(self.cmb_category)
        row1.addStretch(1)
        row1.addWidget(self.btn_analyze)
        row2.addWidget(self.btn_export_excel)
        row2.addWidget(self.btn_export_pdf)
        row2.addWidget(self.btn_export_png)
        row2.addWidget(self.btn_full_current)
        row2.addWidget(self.btn_full_advanced)
        row2.addWidget(self.btn_trend)
        row2.addWidget(self.btn_reason)
        row2.addWidget(self.btn_include_branches)
        row2.addWidget(self.btn_exclude_branches)
        row2.addWidget(self.btn_reset_branch_scope)
        row2.addWidget(self.btn_pick_months_a)
        row2.addWidget(self.btn_pick_months_b)
        row2.addStretch(1)
        self.lbl_quick_hint = QLabel("اختيار مباشر وسريع — تظهر فقط الحقول المطلوبة حسب نوع التحليل.")
        self.lbl_quick_hint.setObjectName("hintLbl")
        row2.addWidget(self.lbl_quick_hint)
        header_root.addLayout(row1)
        header_root.addLayout(row2)
        root.addWidget(header)
        # Summary line
        self.lbl_summary = QLabel("")
        self.lbl_summary.setFont(self._title_font)
        self.lbl_summary.setStyleSheet("color:#0B3B3B;")
        root.addWidget(self.lbl_summary)
        self.lbl_status = QLabel("")
        self.lbl_status.setFont(self._font)
        self.lbl_status.setStyleSheet("color:#555;")
        root.addWidget(self.lbl_status)
        self.lbl_branch_scope = QLabel("نطاق الفروع: كل الفروع")
        self.lbl_branch_scope.setStyleSheet("color:#475569;")
        root.addWidget(self.lbl_branch_scope)
        self.lbl_months_a = QLabel("")
        self.lbl_months_b = QLabel("")
        self.lbl_months_a.setStyleSheet("color:#334155;")
        self.lbl_months_b.setStyleSheet("color:#334155;")
        root.addWidget(self.lbl_months_a)
        root.addWidget(self.lbl_months_b)
        current_page = QWidget()
        self.current_page = current_page
        current_page_layout = QVBoxLayout(current_page)
        current_page_layout.setContentsMargins(0, 0, 0, 0)
        current_page_layout.setSpacing(10)
        mid = QHBoxLayout()
        mid.setSpacing(10)
        tables_box = QVBoxLayout()
        tables_box.setSpacing(10)
        grp1 = QGroupBox("مقارنة البنود")
        grp1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        g1 = QVBoxLayout(grp1)
        g1.setContentsMargins(6, 6, 6, 6)
        self.tbl_metrics = QTableWidget(0, 5)
        self.tbl_metrics.setHorizontalHeaderLabels(["البند", "شهر 1", "شهر 2", "الفرق", "%"])
        self.tbl_metrics.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.tbl_metrics.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tbl_metrics.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_metrics.setSelectionBehavior(QTableWidget.SelectRows)
        g1.addWidget(self.tbl_metrics)
        tables_box.addWidget(grp1)
        grp2 = QGroupBox("مقارنة الفروع (أعلى 12 فرق)")
        grp2.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        g2 = QVBoxLayout(grp2)
        g2.setContentsMargins(6, 6, 6, 6)
        self.tbl_branches = QTableWidget(0, 5)
        self.tbl_branches.setHorizontalHeaderLabels(["الفرع", "شهر 1", "شهر 2", "الفرق", "%"])
        self.tbl_branches.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.tbl_branches.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tbl_branches.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_branches.setSelectionBehavior(QTableWidget.SelectRows)
        g2.addWidget(self.tbl_branches)
        tables_box.addWidget(grp2)
        grp3 = QGroupBox("مساهمون في الفرق (Top 10 موظفين)")
        g3 = QVBoxLayout(grp3)
        self.tbl_employees = QTableWidget(0, 6)
        self.tbl_employees.setHorizontalHeaderLabels(["الكود", "الاسم", "شهر 1", "شهر 2", "الفرق", "أكبر سبب"])
        self.tbl_employees.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_employees.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c in range(2, 6):
            self.tbl_employees.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tbl_employees.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_employees.setSelectionBehavior(QTableWidget.SelectRows)
        g3.addWidget(self.tbl_employees)
        tables_box.addWidget(grp3)
        mid.addLayout(tables_box, 2)
        charts_box = QVBoxLayout()
        charts_box.setSpacing(10)
        charts_box.setContentsMargins(0, 0, 0, 0)
        self.chart_total = self._make_chart_view("إجمالي الرواتب (مقارنة)")
        self.chart_branches = self._make_chart_view("أعلى الفروع فرقًا (Top 12)")
        self.chart_emps = self._make_chart_view("Top الموظفين")
        self.chart_emps.setVisible(False)
        charts_box.addWidget(self.chart_total, 1)
        charts_box.addWidget(self.chart_branches, 1)
        mid.addLayout(charts_box, 2)
        current_page_layout.addLayout(mid, 1)
        self.main_tabs = QTabWidget()
        self.main_tabs.addTab(current_page, "التحليل الحالي")
        self.adv_page = self._build_advanced_payroll_tab()
        self.main_tabs.addTab(self.adv_page, "التحليل المطور")
        root.addWidget(self.main_tabs, 1)
        self.btn_analyze.clicked.connect(self.analyze)
        self.btn_reason.clicked.connect(self.show_reasons)
        self.cmb_mode.currentIndexChanged.connect(self._on_mode_changed)
        self.btn_export_png.clicked.connect(lambda: self.export_report("png"))
        self.btn_export_pdf.clicked.connect(lambda: self.export_report("pdf"))
        self.btn_export_excel.clicked.connect(lambda: self.export_report("excel"))
        self.btn_full_current.clicked.connect(lambda: self._open_fullscreen_viewer("current"))
        self.btn_full_advanced.clicked.connect(lambda: self._open_fullscreen_viewer("advanced"))
        self.btn_trend.clicked.connect(self._open_payroll_trend)
        self.btn_pick_months_a.clicked.connect(lambda: self._pick_months("a"))
        self.btn_pick_months_b.clicked.connect(lambda: self._pick_months("b"))
        self.btn_include_branches.clicked.connect(self._pick_included_branches)
        self.btn_exclude_branches.clicked.connect(self._pick_excluded_branches)
        self.btn_reset_branch_scope.clicked.connect(self._reset_branch_scope)
        self.tbl_branches.cellDoubleClicked.connect(self._on_branch_double_click)
        self.cmb_month_a.currentIndexChanged.connect(lambda *_: self._sync_month_to(self.cmb_month_a, self.cmb_month_a_to))
        self.cmb_month_b.currentIndexChanged.connect(lambda *_: self._sync_month_to(self.cmb_month_b, self.cmb_month_b_to))
    def _apply_soft_shadow(self, widget, blur: int = 20, offset_y: int = 4):
        try:
            effect = QGraphicsDropShadowEffect(widget)
            effect.setBlurRadius(blur)
            effect.setOffset(0, offset_y)
            effect.setColor(self._CARD_SHADOW)
            widget.setGraphicsEffect(effect)
        except Exception:
            pass
    def _apply_visual_phase2(self):
        self.setStyleSheet("""
            QTabWidget::pane{border:1px solid #dbe7f3;border-radius:18px;background:#ffffff;top:-1px;}
            QTabBar::tab{background:#f8fbff;border:1px solid #dbe7f3;border-bottom:none;padding:9px 18px;margin-left:4px;border-top-left-radius:12px;border-top-right-radius:12px;color:#0f172a;font-size:10.5pt;}
            QTabBar::tab:selected{background:#ffffff;color:#0f766e;font-weight:700;}
            QGroupBox{border:1px solid #dbe7f3;border-radius:18px;margin-top:16px;padding:12px 10px 10px 10px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #ffffff, stop:1 #f8fbff);font-weight:700;color:#0f172a;}
            QGroupBox::title{subcontrol-origin:margin;subcontrol-position:top right;padding:2px 10px;background:#ffffff;border-radius:8px;}
            QTableWidget{background:#ffffff;border:1px solid #dbe7f3;border-radius:12px;gridline-color:#e5edf5;selection-background-color:#dbeafe;selection-color:#0f172a;alternate-background-color:#f8fbff;}
            QHeaderView::section{background:#244f94;color:#ffffff;border:none;padding:8px 9px;font-weight:700;}
            QLabel#analyticsKpiCaption{color:#64748b;font-size:9pt;}
            QLabel#analyticsKpiValue{color:#0f172a;font-size:14pt;font-weight:700;}
        """)
        for tbl_name in [
            'tbl_metrics','tbl_branches','tbl_employees','tbl_adv_summary','tbl_adv_top3','tbl_adv_all',
            'tbl_adv_cmp_branches','tbl_adv_cmp_emps','tbl_adv_apps_summary','tbl_adv_apps_all',
            'tbl_adv_apps_cmp_branches','tbl_adv_apps_cmp_emps','tbl_adv_roles','tbl_adv_roles_cmp','tbl_adv_insights'
        ]:
            tbl = getattr(self, tbl_name, None)
            if tbl is not None:
                try:
                    tbl.setAlternatingRowColors(True)
                    tbl.verticalHeader().setVisible(False)
                    tbl.setShowGrid(True)
                    tbl.setStyleSheet('QTableWidget{font-size:10pt;padding:2px;}')
                except Exception:
                    pass
        for frame_name in [
            'kpi_total','kpi_count','kpi_top','kpi_avg',
            'cmp_total_a','cmp_total_b','cmp_delta','cmp_pct',
            'ins_kpi_up','ins_kpi_down','ins_kpi_branch','ins_kpi_job',
            'apps_kpi_total','apps_kpi_top_branch','apps_kpi_top_emp','apps_kpi_avg',
            'roles_kpi_total','roles_kpi_count','roles_kpi_top','roles_kpi_emps'
        ]:
            frame = getattr(self, frame_name, None)
            if frame is not None:
                self._apply_soft_shadow(frame, blur=18, offset_y=3)
        for chart_name in [
            'chart_total','chart_branches','adv_chart_top3','adv_chart_cmp_branches','adv_chart_cmp_emps',
            'adv_apps_chart_top','adv_apps_chart_cmp_branches','adv_apps_chart_cmp_emps',
            'roles_chart_top','roles_chart_cmp','ins_chart'
        ]:
            view = getattr(self, chart_name, None)
            if view is not None:
                self._apply_soft_shadow(view, blur=24, offset_y=5)
    def _make_chart_view(self, title: str) -> QChartView:
        chart = QChart()
        view = QChartView(chart)
        view._analytics_title = title
        view.setRenderHint(QPainter.Antialiasing)
        # Safe layout behavior: charts must expand with the frame instead of
        # forcing a large minimum width that can collapse the surrounding layout.
        view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        view.setMinimumSize(420, 320)
        view.setContentsMargins(0, 0, 0, 0)
        view.setStyleSheet(
            "QChartView{"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0a2f47, stop:0.45 #0f5b7a, stop:1 #08283c);"
            "border:1px solid #18748f; border-radius:28px; padding:14px;}"
        )
        self._apply_chart_theme(chart, title)
        self._apply_soft_shadow(view, blur=28, offset_y=6)
        return view
    def _apply_chart_theme(self, chart: QChart, title: str):
        chart.removeAllSeries()
        try:
            for ax in list(chart.axes()):
                chart.removeAxis(ax)
        except Exception:
            pass
        chart.setTitle(title)
        chart.setTitleBrush(QBrush(self._CHART_TEXT))
        chart.setTitleFont(QFont("Tahoma", 12, QFont.Bold))
        chart.setBackgroundVisible(False)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(QColor(255, 255, 255, 16)))
        chart.setPlotAreaBackgroundPen(QPen(QColor(255, 255, 255, 34)))
        chart.setMargins(QMargins(24, 18, 24, 92))
        try:
            chart.setAnimationOptions(QChart.SeriesAnimations)
        except Exception:
            pass
        chart.legend().setVisible(True)
        chart.legend().setAlignment(Qt.AlignBottom)
        chart.legend().setLabelColor(self._CHART_TEXT)
        chart.legend().setFont(QFont("Tahoma", 9))
    def _style_category_axis(self, ax: QBarCategoryAxis):
        ax.setLabelsBrush(QBrush(self._CHART_TEXT))
        ax.setGridLineVisible(False)
        ax.setLinePen(QPen(self._CHART_MUTED))
        ax.setLabelsFont(QFont("Tahoma", 10))
        try:
            ax.setLabelsAngle(-12)
        except Exception:
            pass
        try:
            ax.setTruncateLabels(False)
        except Exception:
            pass
    def _style_value_axis(self, ay: QValueAxis):
        ay.setLabelsBrush(QBrush(self._CHART_TEXT))
        ay.setGridLineColor(QColor("#6fb3c5"))
        ay.setLinePen(QPen(self._CHART_MUTED))
        ay.setLabelsFont(QFont("Tahoma", 9))
    def _render_donut_chart(self, view: QChartView, title: str, labels, values, center_text: str = ""):
        self._clear_chart(view)
        chart = view.chart()
        self._apply_chart_theme(chart, title)
        series = QPieSeries()
        series.setHoleSize(0.68)
        series.setPieSize(0.78)
        palette = [self._CHART_ACCENT_1, self._CHART_ACCENT_2, self._CHART_ACCENT_3, self._CHART_ACCENT_4]
        total = sum(float(v or 0.0) for v in values)
        for i, (label, value) in enumerate(zip(labels, values)):
            val = float(value or 0.0)
            sl = series.append(str(label), val)
            sl.setColor(palette[i % len(palette)])
            sl.setBorderColor(QColor("#e2e8f0"))
            sl.setLabelVisible(False)
        chart.addSeries(series)
        if center_text:
            chart.setTitle(f"{title}\n{center_text}")
        elif total:
            chart.setTitle(f"{title}\n{_fmt_money(total)}")
    # ---------------- Data loading ----------------
    def _sync_month_to(self, start_combo: QComboBox, end_combo: QComboBox):
        try:
            if end_combo.currentIndex() < start_combo.currentIndex():
                end_combo.setCurrentIndex(start_combo.currentIndex())
        except Exception:
            pass
    def _all_months(self) -> List[str]:
        return [self.cmb_month_a.itemText(i) for i in range(self.cmb_month_a.count()) if self.cmb_month_a.itemText(i)]
    def _selection_label(self, side: str, start_month: str, end_month: str) -> str:
        selected = self._selected_months_a if side == "a" else self._selected_months_b
        if selected:
            if len(selected) <= 4:
                return " ، ".join(selected)
            return f"{selected[0]} ... {selected[-1]} (عدد {len(selected)})"
        return f"شهر واحد: {start_month}" if start_month==end_month else self._range_label(start_month, end_month)
    def _selected_or_range_months(self, side: str, start_month: str, end_month: str) -> List[str]:
        selected = self._selected_months_a if side == "a" else self._selected_months_b
        if selected:
            all_months = set(self._all_months())
            return [m for m in selected if m in all_months]
        return self._months_between(start_month, end_month)
    def _update_month_labels(self):
        mode = (self.cmb_mode.currentText() or "").strip()
        if mode == "شهر واحد":
            m = self.cmb_month_a.currentText().strip()
            self.lbl_months_a.setText(f"الشهر المختار: {m}" if m else "")
            self.lbl_months_b.setText("")
        elif mode == "عدة شهور":
            start_m = self.cmb_month_a.currentText().strip()
            end_m = self.cmb_month_a_to.currentText().strip() or start_m
            self.lbl_months_a.setText(f"الفترة المختارة: {self._range_label(start_m, end_m)}" if start_m else "")
            self.lbl_months_b.setText("")
        elif mode == "مقارنة شهرين":
            self.lbl_months_a.setText(f"شهر 1: {self.cmb_month_a.currentText().strip()}")
            self.lbl_months_b.setText(f"شهر 2: {self.cmb_month_b.currentText().strip()}")
        else:
            y = self.cmb_year.currentText().strip()
            self.lbl_months_a.setText(f"السنة المختارة: {y}" if y else "")
            self.lbl_months_b.setText("")
        try:
            if hasattr(self, 'lbl_period_bar'):
                txt1 = self.lbl_months_a.text().strip()
                txt2 = self.lbl_months_b.text().strip()
                parts = [p for p in [txt1, txt2] if p]
                self.lbl_period_bar.setText(" | ".join(parts) if parts else "الاختيار الحالي من الشريط العلوي — اضغط تحديث التحليل بعد تعديل الفلاتر.")
        except Exception:
            pass
    def _pick_months(self, side: str):
        months = self._all_months()
        dlg = QDialog(self)
        dlg.setWindowTitle("اختيار شهور المقارنة")
        dlg.resize(360, 420)
        dlg.setStyleSheet("QDialog{background:#ffffff;color:#111;} QCheckBox{padding:4px;font-size:12px;} QPushButton{padding:6px 12px;}")
        layout = QVBoxLayout(dlg)
        info = QLabel("اختر شهرًا واحدًا أو عدة شهور. لو لم تحدد شيئًا سيستخدم النظام من/إلى.")
        info.setWordWrap(True)
        layout.addWidget(info)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        host = QWidget(); host_l = QVBoxLayout(host)
        host_l.setContentsMargins(8,8,8,8)
        current = set(self._selected_months_a if side == 'a' else self._selected_months_b)
        boxes = []
        for m in months:
            cb = QCheckBox(m)
            cb.setChecked(m in current)
            host_l.addWidget(cb)
            boxes.append(cb)
        host_l.addStretch(1)
        scroll.setWidget(host)
        layout.addWidget(scroll, 1)
        btns = QHBoxLayout()
        btn_clear = QPushButton("مسح الاختيار")
        btn_ok = QPushButton("اعتماد")
        btn_cancel = QPushButton("إلغاء")
        btns.addWidget(btn_clear)
        btns.addStretch(1)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        layout.addLayout(btns)
        def _clear():
            for cb in boxes:
                cb.setChecked(False)
        btn_clear.clicked.connect(_clear)
        btn_cancel.clicked.connect(dlg.reject)
        btn_ok.clicked.connect(dlg.accept)
        if dlg.exec() == QDialog.Accepted:
            picked = [cb.text() for cb in boxes if cb.isChecked()]
            picked.sort()
            if side == 'a':
                self._selected_months_a = picked
            else:
                self._selected_months_b = picked
            self._update_month_labels()
    def _load_choices(self):
        months: List[str] = []
        branches: List[str] = []
        jobs: List[str] = []
        with self.session_factory() as s:
            months = [m for (m,) in s.execute(select(PayrollRun.month).distinct().order_by(PayrollRun.month.desc())).all() if m]
            jobs = [j for (j,) in s.execute(select(Employee.job_title).distinct().order_by(Employee.job_title.asc())).all() if j]
        try:
            branches = [b for b in (get_master_branches(self.session_factory) or []) if normalize_branch_name(b)]
        except Exception:
            branches = []
        self.cmb_month_a.clear()
        self.cmb_month_b.clear()
        self.cmb_year.clear()
        self.cmb_branch.clear()
        for m in months:
            self.cmb_month_a.addItem(m)
            self.cmb_month_a_to.addItem(m)
            self.cmb_month_b.addItem(m)
            self.cmb_month_b_to.addItem(m)
        # default two different months if possible
        if len(months) >= 2:
            self.cmb_month_a.setCurrentIndex(1)
            self.cmb_month_a_to.setCurrentIndex(1)
            self.cmb_month_b.setCurrentIndex(0)
            self.cmb_month_b_to.setCurrentIndex(0)
        elif len(months) == 1:
            self.cmb_month_a_to.setCurrentIndex(0)
            self.cmb_month_b_to.setCurrentIndex(0)
        years = sorted({m.split("-")[0] for m in months if "-" in m}, reverse=True)
        for y in years:
            self.cmb_year.addItem(y)
        self.cmb_branch.addItem("الكل")
        for b in branches:
            self.cmb_branch.addItem(b)
        if hasattr(self, "cmb_adv_job"):
            self.cmb_adv_job.clear()
            self.cmb_adv_job.addItem("الكل")
            for j in jobs:
                self.cmb_adv_job.addItem(j)
        self._update_month_labels()
        self._update_branch_scope_label()
        self._update_branch_buttons_text()
        self._update_branch_buttons_text()
    def _all_branch_names(self) -> List[str]:
        out = []
        for i in range(self.cmb_branch.count()):
            t = self.cmb_branch.itemText(i).strip()
            if t and t != "الكل" and t not in out:
                out.append(t)
        return out
    def _update_branch_scope_label(self):
        include_txt = "كل الفروع" if not self._included_branches else ("تضمين: " + "، ".join(self._included_branches[:4]) + (" ..." if len(self._included_branches) > 4 else ""))
        exclude_txt = "" if not self._excluded_branches else (" | استثناء: " + "، ".join(self._excluded_branches[:4]) + (" ..." if len(self._excluded_branches) > 4 else ""))
        self.lbl_branch_scope.setText("نطاق الفروع: " + include_txt + exclude_txt)
    def _pick_included_branches(self):
        dlg = _BranchMultiSelectDialog(self, "اختيار الفروع المطلوب تضمينها", self._all_branch_names(), self._included_branches)
        dlg.setStyleSheet("""
            QDialog { background-color: #f6f8fb; color: #111827; }
            QLabel { color: #334155; background: transparent; }
            QLineEdit { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; selection-background-color: #bfdbfe; }
            QListWidget { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; outline: 0; }
            QListWidget::item { background-color: #ffffff; color: #111827; padding: 6px 8px; border-bottom: 1px solid #eef2f7; }
            QListWidget::item:selected { background-color: #dbeafe; color: #111827; }
            QPushButton { background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 12px; min-height: 32px; }
            QPushButton:hover { background-color: #eff6ff; border-color: #93c5fd; }
            QPushButton#primaryBtn { background-color: #2563eb; color: white; border: 1px solid #2563eb; font-weight: 600; }
            QPushButton#primaryBtn:hover { background-color: #1d4ed8; border-color: #1d4ed8; }
        """)
        if dlg.exec():
            self._included_branches = dlg.selected_branches()
            # avoid overlap conflict
            self._excluded_branches = [b for b in self._excluded_branches if b not in self._included_branches]
            self._update_branch_scope_label()
        self._update_branch_buttons_text()
    def _pick_excluded_branches(self):
        dlg = _BranchMultiSelectDialog(self, "اختيار الفروع المطلوب استثناؤها", self._all_branch_names(), self._excluded_branches)
        dlg.setStyleSheet("""
            QDialog { background-color: #f6f8fb; color: #111827; }
            QLabel { color: #334155; background: transparent; }
            QLineEdit { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; selection-background-color: #bfdbfe; }
            QListWidget { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; outline: 0; }
            QListWidget::item { background-color: #ffffff; color: #111827; padding: 6px 8px; border-bottom: 1px solid #eef2f7; }
            QListWidget::item:selected { background-color: #dbeafe; color: #111827; }
            QPushButton { background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 12px; min-height: 32px; }
            QPushButton:hover { background-color: #eff6ff; border-color: #93c5fd; }
            QPushButton#primaryBtn { background-color: #2563eb; color: white; border: 1px solid #2563eb; font-weight: 600; }
            QPushButton#primaryBtn:hover { background-color: #1d4ed8; border-color: #1d4ed8; }
        """)
        if dlg.exec():
            self._excluded_branches = dlg.selected_branches()
            self._included_branches = [b for b in self._included_branches if b not in self._excluded_branches]
            self._update_branch_scope_label()
        self._update_branch_buttons_text()
    
    def _update_branch_buttons_text(self):
        inc = len(self._included_branches)
        exc = len(self._excluded_branches)
        self.btn_include_branches.setText(f"فروع محددة ({inc})" if inc else "فروع محددة")
        self.btn_exclude_branches.setText(f"استثناء فروع ({exc})" if exc else "استثناء فروع")
    def _reset_branch_scope(self):
        self._included_branches = []
        self._excluded_branches = []
        self._update_branch_scope_label()
        self._update_branch_buttons_text()
    def _branch_allowed(self, branch_name: Optional[str]) -> bool:
        br = normalize_branch_name(branch_name or "")
        if not br:
            return False
        single = normalize_branch_name(self.cmb_branch.currentText().strip()) or "الكل"
        included = {normalize_branch_name(b) for b in self._included_branches if normalize_branch_name(b)}
        excluded = {normalize_branch_name(b) for b in self._excluded_branches if normalize_branch_name(b)}
        if single and single != "الكل" and br != single:
            return False
        if included and br not in included:
            return False
        if excluded and br in excluded:
            return False
        return True
    def _category_key(self) -> Optional[str]:
        t = self.cmb_category.currentText().strip()
        if t == "عادي":
            return "normal"
        if t == "طيارين":
            return "pilot"
        return None
    def _on_mode_changed(self):
        """Compact smart filter UX without changing payroll calculations."""
        mode = (self.cmb_mode.currentText() or "").strip()
        is_single = mode == "شهر واحد"
        is_compare = mode == "مقارنة شهرين"
        is_period = mode == "عدة شهور"
        is_year = mode == "تحليل سنة كاملة"
        # visibility
        self.lbl_year.setVisible(is_year)
        self.cmb_year.setVisible(is_year)
        self.lbl_month_a.setVisible(not is_year)
        self.cmb_month_a.setVisible(not is_year)
        self.lbl_month_a_to.setVisible(is_period)
        self.cmb_month_a_to.setVisible(is_period)
        self.btn_pick_months_a.setVisible(is_period)
        self.lbl_month_b.setVisible(is_compare)
        self.cmb_month_b.setVisible(is_compare)
        self.lbl_month_b_to.setVisible(False)
        self.cmb_month_b_to.setVisible(False)
        self.btn_pick_months_b.setVisible(False)
        # labels / captions
        if is_single:
            self.lbl_month_a.setText("الشهر:")
            self.lbl_quick_hint.setText("تحليل مباشر لشهر واحد فقط — مناسب للقراءة السريعة.")
            self.lbl_summary.setText("وضع: شهر واحد — اختر الشهر ثم اضغط تحديث التحليل")
        elif is_compare:
            self.lbl_month_a.setText("الشهر 1:")
            self.lbl_month_b.setText("الشهر 2:")
            self.lbl_quick_hint.setText("قارن بين شهرين فقط — كل عمود يمثل شهرًا فعليًا.")
            self.lbl_summary.setText("وضع: مقارنة شهرين — اختر الشهر 1 والشهر 2 ثم اضغط تحديث التحليل")
        elif is_period:
            self.lbl_month_a.setText("من:")
            self.lbl_quick_hint.setText("فترة عدة شهور — اختر من وإلى أو استخدم اختيار شهور الفترة.")
            self.lbl_summary.setText("وضع: عدة شهور — اختر من وإلى لنفس الفترة ثم اضغط تحديث التحليل")
        else:
            self.lbl_quick_hint.setText("تحليل سنة كاملة — اختر السنة وستظهر الشهور تلقائيًا داخل الرسم.")
            self.lbl_summary.setText("وضع: تحليل سنة كاملة — اختر السنة ثم اضغط تحديث التحليل")
        self.lbl_status.setText("")
        self._update_month_labels()
        try:
            if hasattr(self, "main_tabs"):
                self.main_tabs.setTabEnabled(1, not is_year)
        except Exception:
            pass
    # Backward-compatible alias (some builds referenced a double-underscore handler)
    def __on_mode_changed(self):
        return self._on_mode_changed()
    def _resolve_mode_periods(self) -> Tuple[str, str, str, str]:
        mode = (self.cmb_mode.currentText() or "").strip()
        month_a = self.cmb_month_a.currentText().strip()
        month_a_to = self.cmb_month_a_to.currentText().strip() or month_a
        month_b = self.cmb_month_b.currentText().strip()
        month_b_to = self.cmb_month_b_to.currentText().strip() or month_b
        if mode == "شهر واحد":
            return month_a, month_a, month_a, month_a
        if mode == "عدة شهور":
            end_month = month_a_to or month_a
            return month_a, end_month, month_a, end_month
        if mode == "مقارنة شهرين":
            month_b = month_b or month_a
            return month_a, month_a, month_b, month_b
        return month_a, month_a_to or month_a, month_b or month_a, month_b_to or month_b or month_a
    def _normalize_range(self, start_month: str, end_month: str) -> Tuple[str, str]:
        start_month = (start_month or '').strip()
        end_month = (end_month or '').strip()
        if not start_month:
            return end_month, end_month
        if not end_month:
            return start_month, start_month
        return (start_month, end_month) if start_month <= end_month else (end_month, start_month)
    def _range_label(self, start_month: str, end_month: str) -> str:
        start_month, end_month = self._normalize_range(start_month, end_month)
        return start_month if start_month == end_month else f"{start_month} → {end_month}"
    def _months_between(self, start_month: str, end_month: str) -> List[str]:
        start_month, end_month = self._normalize_range(start_month, end_month)
        months = []
        for i in range(self.cmb_month_a.count()):
            m = self.cmb_month_a.itemText(i)
            if start_month <= m <= end_month:
                months.append(m)
        return months
    def _payroll_totals_for_range(self, start_month: str, end_month: str, branch: Optional[str], category: Optional[str]) -> Dict[str, float]:
        totals: Dict[str, float] = defaultdict(float)
        for m in self._months_between(start_month, end_month):
            data = self._payroll_totals_for_month(m, branch=branch, category=category)
            for k, v in data.items():
                totals[k] += float(v or 0.0)
        return dict(totals)
    def _payroll_totals_for_months(self, months: List[str], branch: Optional[str], category: Optional[str]) -> Dict[str, float]:
        totals: Dict[str, float] = defaultdict(float)
        for m in months:
            data = self._payroll_totals_for_month(m, branch=branch, category=category)
            for k, v in data.items():
                totals[k] += float(v or 0.0)
        return dict(totals)
    def _branch_deltas_for_month_lists(self, months_a: List[str], months_b: List[str], category: Optional[str]) -> List[Tuple[str, float, float]]:
        def _totals(months: List[str]) -> Dict[str, float]:
            out: Dict[str, float] = defaultdict(float)
            for m in months:
                for br, a, _b in self._branch_deltas(m, m, category=category):
                    out[str(br or "غير محدد")] += float(a or 0.0)
            return out
        da = _totals(months_a)
        db = _totals(months_b)
        all_br = set(da.keys()) | set(db.keys())
        out = [(br, float(da.get(br, 0.0)), float(db.get(br, 0.0))) for br in all_br]
        out.sort(key=lambda x: abs(x[2] - x[1]), reverse=True)
        return out
    def _employee_payroll_for_months(self, months: List[str], branch: Optional[str], category: Optional[str], job: Optional[str] = None):
        agg = {}
        for m in months:
            for r in self._employee_payroll_for_month(m, branch, category, job=job):
                code = r['code'] or f"NO_CODE::{r['name']}::{r['branch']}"
                cur = agg.setdefault(code, {
                    'code': r['code'], 'name': r['name'], 'branch': r['branch'], 'job': r.get('job', 'غير محدد'),
                    'net': 0.0, 'apps': 0.0, 'amount': 0.0, 'total_due': 0.0, 'total_due_with_commission': 0.0,
                    'basic': 0.0, 'advances': 0.0, 'adv_daily': 0.0, 'adv_day20': 0.0, 'carried': 0.0, 'installment': 0.0,
                    'actual_without_apps': 0.0, 'insurance': 0.0, 'fellowship': 0.0, 'deduction_days': 0.0
                })
                cur['net'] += float(r.get('net', 0.0))
                cur['apps'] += float(r.get('apps', 0.0))
                cur['amount'] += float(r.get('amount', 0.0))
                cur['total_due'] += float(r.get('total_due', 0.0))
                cur['total_due_with_commission'] += float(r.get('total_due_with_commission', 0.0))
                cur['basic'] += float(r.get('basic', 0.0))
                cur['advances'] += float(r.get('advances', 0.0))
                cur['adv_daily'] += float(r.get('adv_daily', 0.0))
                cur['adv_day20'] += float(r.get('adv_day20', 0.0))
                cur['carried'] += float(r.get('carried', 0.0))
                cur['installment'] += float(r.get('installment', 0.0))
                cur['actual_without_apps'] += float(r.get('actual_without_apps', 0.0))
                cur['insurance'] += float(r.get('insurance', 0.0))
                cur['fellowship'] += float(r.get('fellowship', 0.0))
                cur['deduction_days'] += float(r.get('deduction_days', 0.0))
        rows = list(agg.values())
        rows.sort(key=lambda x: x['amount'], reverse=True)
        return rows
    def _branch_deltas_range(self, start_a: str, end_a: str, start_b: str, end_b: str, category: Optional[str]) -> List[Tuple[str, float, float]]:
        def _range_totals(start_month: str, end_month: str) -> Dict[str, float]:
            out: Dict[str, float] = defaultdict(float)
            for m in self._months_between(start_month, end_month):
                for br, a, _b in self._branch_deltas(m, m, category=category):
                    out[str(br or "غير محدد")] += float(a or 0.0)
            return out
        da = _range_totals(start_a, end_a)
        db = _range_totals(start_b, end_b)
        all_br = set(da.keys()) | set(db.keys())
        out = [(br, float(da.get(br, 0.0)), float(db.get(br, 0.0))) for br in all_br]
        out.sort(key=lambda x: abs(x[2] - x[1]), reverse=True)
        return out
    def _employee_payroll_for_range(self, start_month: str, end_month: str, branch: Optional[str], category: Optional[str]):
        agg = {}
        for m in self._months_between(start_month, end_month):
            for r in self._employee_payroll_for_month(m, branch, category, job=job):
                code = r['code'] or f"NO_CODE::{r['name']}::{r['branch']}"
                cur = agg.setdefault(code, {
                    'code': r['code'], 'name': r['name'], 'branch': r['branch'], 'job': r.get('job', 'غير محدد'),
                    'net': 0.0, 'apps': 0.0, 'amount': 0.0, 'total_due': 0.0, 'total_due_with_commission': 0.0,
                    'basic': 0.0, 'advances': 0.0, 'adv_daily': 0.0, 'adv_day20': 0.0, 'carried': 0.0, 'installment': 0.0,
                    'actual_without_apps': 0.0, 'insurance': 0.0, 'fellowship': 0.0, 'deduction_days': 0.0
                })
                cur['net'] += float(r.get('net', 0.0))
                cur['apps'] += float(r.get('apps', 0.0))
                cur['amount'] += float(r.get('amount', 0.0))
                cur['total_due'] += float(r.get('total_due', 0.0))
                cur['total_due_with_commission'] += float(r.get('total_due_with_commission', 0.0))
                cur['basic'] += float(r.get('basic', 0.0))
                cur['advances'] += float(r.get('advances', 0.0))
                cur['adv_daily'] += float(r.get('adv_daily', 0.0))
                cur['adv_day20'] += float(r.get('adv_day20', 0.0))
                cur['carried'] += float(r.get('carried', 0.0))
                cur['installment'] += float(r.get('installment', 0.0))
                cur['actual_without_apps'] += float(r.get('actual_without_apps', 0.0))
                cur['insurance'] += float(r.get('insurance', 0.0))
                cur['fellowship'] += float(r.get('fellowship', 0.0))
                cur['deduction_days'] += float(r.get('deduction_days', 0.0))
        rows = list(agg.values())
        rows.sort(key=lambda x: x['amount'], reverse=True)
        return rows
    def _payroll_totals_for_month(self, month: str, branch: Optional[str], category: Optional[str]) -> Dict[str, float]:
        bkey = (branch or "الكل")
        ckey = (category or "all")
        cache_key = (month, bkey, ckey)
        if cache_key in self._cache_totals:
            return dict(self._cache_totals[cache_key])
        rows = self._employee_month_financial_rows(month, branch, category, job=None)
        data = {
            "إجمالي شامل العمولة": sum(float(r.get('total_due_with_commission', 0.0)) for r in rows),
            "صافي المرتبات": sum(float(r.get('net', 0.0)) for r in rows),
            "إجمالي المستحق": sum(float(r.get('total_due', 0.0)) for r in rows),
            "المرتب الأساسي": sum(float(r.get('basic', 0.0)) for r in rows),
            "التطبيقات": sum(float(r.get('apps', 0.0)) for r in rows),
            "التكلفة الفعلية": sum(float(r.get('amount', 0.0)) for r in rows),
            "عمولة فوري": 0.0,
            "سلف (إجمالي)": sum(float(r.get('adv_daily', 0.0)) + float(r.get('adv_day20', 0.0)) for r in rows),
            "سلف يومية": sum(float(r.get('adv_daily', 0.0)) for r in rows),
            "سلف يوم 20": sum(float(r.get('adv_day20', 0.0)) for r in rows),
            "تأمينات": sum(float(r.get('insurance', 0.0)) for r in rows),
            "صندوق الزمالة": sum(float(r.get('fellowship', 0.0)) for r in rows),
        }
        self._cache_totals[cache_key] = dict(data)
        return data
    def _scope_branch_names_for_compare(self) -> List[str]:
        names: List[str] = []
        single = normalize_branch_name(self.cmb_branch.currentText().strip()) or "الكل"
        if single and single != "الكل":
            names.append(single)
        elif self._included_branches:
            names.extend([normalize_branch_name(b) for b in self._included_branches if normalize_branch_name(b)])
        else:
            names.extend([normalize_branch_name(b) for b in self._all_branch_names() if normalize_branch_name(b) and normalize_branch_name(b) != "الكل"])
        excluded = {normalize_branch_name(b) for b in self._excluded_branches if normalize_branch_name(b)}
        out = []
        seen = set()
        for br in names:
            if not br or br in excluded or br in seen:
                continue
            seen.add(br)
            out.append(br)
        return out
    def _branch_deltas(self, month_a: str, month_b: str, category: Optional[str]) -> List[Tuple[str, float, float]]:
        ckey = (category or "all")
        scope_key = tuple(self._scope_branch_names_for_compare())
        cache_key = (month_a, month_b, ckey, scope_key)
        if cache_key in self._cache_branch_deltas:
            return list(self._cache_branch_deltas[cache_key])
        def _totals_by_branch(month: str) -> Dict[str, float]:
            d: Dict[str, float] = defaultdict(float)
            for r in self._employee_month_financial_rows(month, branch=None, category=category, job=None):
                br = normalize_branch_name(r.get('branch') or '')
                if not br:
                    continue
                d[br] += float(r.get('total_due', 0.0))
            return d
        da = _totals_by_branch(month_a)
        db = _totals_by_branch(month_b)
        scoped = set(self._scope_branch_names_for_compare())
        master_branches = {normalize_branch_name(b) for b in (get_master_branches(self.session_factory) or []) if normalize_branch_name(b)}
        all_br = set(da.keys()) | set(db.keys())
        if scoped:
            all_br |= scoped
        else:
            all_br |= master_branches
        out: List[Tuple[str, float, float]] = []
        for br in all_br:
            if not self._branch_allowed(br):
                continue
            out.append((br, float(da.get(br, 0.0)), float(db.get(br, 0.0))))
        out.sort(key=lambda x: (abs(x[2] - x[1]), abs(x[2]), x[0]), reverse=True)
        self._cache_branch_deltas[cache_key] = list(out)
        return out
    def _fill_metrics_table(self, rows: List[MetricRow], month_a: str, month_b: str):
        self.tbl_metrics.setRowCount(0)
        for r in rows:
            row = self.tbl_metrics.rowCount()
            self.tbl_metrics.insertRow(row)
            it0 = QTableWidgetItem(r.key)
            it1 = QTableWidgetItem(_fmt_money(r.a))
            it2 = QTableWidgetItem(_fmt_money(r.b))
            it3 = QTableWidgetItem(_fmt_money(r.delta))
            it4 = QTableWidgetItem(f"{r.pct:.1f}%")
            # store raw delta
            it3.setData(Qt.UserRole, float(r.delta))
            for it in (it0, it1, it2, it3, it4):
                it.setFont(self._font)
                it.setTextAlignment(Qt.AlignCenter)
            it0.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tbl_metrics.setItem(row, 0, it0)
            self.tbl_metrics.setItem(row, 1, it1)
            self.tbl_metrics.setItem(row, 2, it2)
            self.tbl_metrics.setItem(row, 3, it3)
            self.tbl_metrics.setItem(row, 4, it4)
    def _fill_branches_table(self, rows: List[Tuple[str, float, float]], month_a: str, month_b: str):
        self.tbl_branches.setRowCount(0)
        top = rows[:12]
        for br, a, b in top:
            d = float(b) - float(a)
            pct = 0.0 if float(a) == 0 else (d / float(a) * 100.0)
            row = self.tbl_branches.rowCount()
            self.tbl_branches.insertRow(row)
            items = [
                QTableWidgetItem(str(br)),
                QTableWidgetItem(_fmt_money(a)),
                QTableWidgetItem(_fmt_money(b)),
                QTableWidgetItem(_fmt_money(d)),
                QTableWidgetItem(f"{pct:.1f}%"),
            ]
            items[3].setData(Qt.UserRole, float(d))
            for i, it in enumerate(items):
                it.setFont(self._font)
                it.setTextAlignment(Qt.AlignCenter)
                if i == 0:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_branches.setItem(row, i, it)
    # ---------------- Charts (QtCharts) ----------------
    def _clear_chart(self, view: QChartView):
        c = view.chart()
        self._apply_chart_theme(c, getattr(view, '_analytics_title', c.title() or ''))
    def _render_total_compare_chart(self, month_a: str, month_b: str, a: Dict[str, float], b: Dict[str, float]):
        self._clear_chart(self.chart_total)
        chart = self.chart_total.chart()
        self._apply_chart_theme(chart, "التكلفة الفعلية (صافي المرتبات + التطبيقات) — مقارنة")
        # bar series with gradient-like look (two sets)
        s = QBarSeries()
        set_a = QBarSet(month_a)
        set_b = QBarSet(month_b)
        set_a.append(float(a.get("التكلفة الفعلية", 0.0)))
        set_b.append(float(b.get("التكلفة الفعلية", 0.0)))
        # "3D-like" effect: slightly darker border by setting alpha colors
        set_a.setColor(Qt.GlobalColor.darkCyan)
        set_b.setColor(Qt.GlobalColor.darkYellow)
        s.append(set_a)
        s.append(set_b)
        chart.addSeries(s)
        axis_x = QBarCategoryAxis()
        axis_x.append(["الإجمالي"])
        chart.addAxis(axis_x, Qt.AlignBottom)
        s.attachAxis(axis_x)
        axis_y = QValueAxis()
        axis_y.setLabelFormat("%0.0f")
        chart.addAxis(axis_y, Qt.AlignLeft)
        s.attachAxis(axis_y)
    def _render_branch_delta_chart(self, month_a: str, month_b: str, rows: List[Tuple[str, float, float]]):
        self._clear_chart(self.chart_branches)
        chart = self.chart_branches.chart()
        self._apply_chart_theme(chart, "أعلى الفروع فرقًا (Top 12) — التكلفة الفعلية")
        top = rows[:12]
        cats = [br for (br, _, _) in top]
        s = QBarSeries()
        set_a = QBarSet(month_a)
        set_b = QBarSet(month_b)
        set_a.setColor(Qt.GlobalColor.darkCyan)
        set_b.setColor(Qt.GlobalColor.darkYellow)
        for br, a, b in top:
            set_a.append(float(a))
            set_b.append(float(b))
        s.append(set_a)
        s.append(set_b)
        chart.addSeries(s)
        axis_x = QBarCategoryAxis()
        axis_x.append(cats)
        chart.addAxis(axis_x, Qt.AlignBottom)
        s.attachAxis(axis_x)
        axis_y = QValueAxis()
        axis_y.setLabelFormat("%0.0f")
        chart.addAxis(axis_y, Qt.AlignLeft)
        s.attachAxis(axis_y)
    def _render_year_line_chart(self, year: str, totals: List[Tuple[str, float]]):
        self._clear_chart(self.chart_total)
        chart = self.chart_total.chart()
        self._apply_chart_theme(chart, f"التكلفة الفعلية خلال سنة {year} (صافي + تطبيقات)")
        series = QLineSeries()
        series.setName("الإجمالي")
        # x axis uses index (0..n-1) with month labels
        labels = []
        for i, (m, v) in enumerate(totals):
            series.append(i, float(v))
            labels.append(m)
        chart.addSeries(series)
        axis_x = QBarCategoryAxis()
        axis_x.append(labels)
        chart.addAxis(axis_x, Qt.AlignBottom)
        series.attachAxis(axis_x)
        axis_y = QValueAxis()
        axis_y.setLabelFormat("%0.0f")
        chart.addAxis(axis_y, Qt.AlignLeft)
        series.attachAxis(axis_y)
    
    # ---------------- Actions ----------------
    def analyze(self):
        """Run analysis based on current selections (safe, read-only)."""
        try:
            self._set_busy(True)
            self._cache_totals.clear(); self._cache_branch_deltas.clear()
            self.lbl_status.setText("جاري التحليل ...")
            mode = self.cmb_mode.currentText().strip()
            branch = self.cmb_branch.currentText().strip() or "الكل"
            category = self._category_key()
            if mode == "تحليل سنة كاملة":
                year = self.cmb_year.currentText().strip()
                if not year:
                    self._msg("تنبيه", "اختر السنة أولاً.")
                    return
                # collect months within the selected year
                months = []
                for i in range(self.cmb_month_a.count()):
                    m = self.cmb_month_a.itemText(i)
                    if isinstance(m, str) and m.startswith(year + "-"):
                        months.append(m)
                months.sort()
                totals = []
                for m in months:
                    d = self._payroll_totals_for_month(m, branch=branch, category=category)
                    totals.append((m, float(d.get("التكلفة الفعلية", 0.0))))
                self._render_year_line_chart(year, totals)
                self._clear_chart(self.chart_branches)
                self._clear_chart(self.chart_emps)
                self.tbl_metrics.setRowCount(0)
                self.tbl_branches.setRowCount(0)
                self.tbl_employees.setRowCount(0)
                if totals:
                    first = totals[0][1]
                    last = totals[-1][1]
                    delta = last - first
                    pct = 0.0 if first == 0 else (delta / first) * 100.0
                    self.lbl_summary.setText(f"إجمالي {year}: {_fmt_money(sum(v for _, v in totals))} | الفرق (أول/آخر): {_fmt_money(delta)} ({pct:.1f}%)")
                else:
                    self.lbl_summary.setText("لا توجد بيانات لهذه السنة حسب الفلاتر الحالية.")
                self.lbl_status.setText("تم.")
                return
            month_a, month_a_to, month_b, month_b_to = self._resolve_mode_periods()
            if not month_a or not month_b:
                self._msg("تنبيه", "اختر الفترة المطلوبة أولاً.")
                return
            label_a = self._selection_label("a", month_a, month_a_to)
            label_b = self._selection_label("b", month_b, month_b_to)
            a = self._payroll_totals_for_months(self._selected_or_range_months("a", month_a, month_a_to), branch=branch, category=category)
            b = self._payroll_totals_for_months(self._selected_or_range_months("b", month_b, month_b_to), branch=branch, category=category)
            keys = [
                "إجمالي شامل العمولة",
                "صافي المرتبات",
                "إجمالي المستحق",
                "المرتب الأساسي",
                "التطبيقات",
                "التكلفة الفعلية",
                "عمولة فوري",
                "سلف يومية",
                "سلف يوم 20",
                "تأمينات",
                "صندوق الزمالة",
            ]
            rows = [MetricRow(k, float(a.get(k, 0.0)), float(b.get(k, 0.0))) for k in keys]
            self._fill_metrics_table(rows, label_a, label_b)
            # Summary
            total_a = float(a.get("التكلفة الفعلية", 0.0))
            total_b = float(b.get("التكلفة الفعلية", 0.0))
            delta = total_b - total_a
            pct = 0.0 if total_a == 0 else (delta / total_a) * 100.0
            self.lbl_summary.setText(
                f"إجمالي ({label_a}) = {_fmt_money(total_a)} | إجمالي ({label_b}) = {_fmt_money(total_b)} | الفرق = {_fmt_money(delta)} ({pct:.1f}%)"
            )
            # Charts
            self._render_total_compare_chart(label_a, label_b, a, b)
            # Branch deltas and charts
            bd = self._branch_deltas_for_month_lists(self._selected_or_range_months("a", month_a, month_a_to), self._selected_or_range_months("b", month_b, month_b_to), category=category)
            self._fill_branches_table(bd, label_a, label_b)
            self._render_branch_delta_chart(label_a, label_b, bd)
            # Employees drill-down default branch
            branch_for_emps = branch
            if branch_for_emps == "الكل":
                branch_for_emps = bd[0][0] if bd else "الكل"
            self._fill_employees_table(month_a, month_a_to, month_b, month_b_to, branch=branch_for_emps, category=category)
            self._refresh_advanced(month_a, month_a_to, month_b, month_b_to, branch=branch, category=category)
            self.lbl_status.setText("تم.")
        except Exception as e:
            self._msg("خطأ", f"حدث خطأ أثناء التحليل:\n{e}")
            self.lbl_status.setText("")
        try:
            if hasattr(self, "main_tabs"):
                self.main_tabs.setTabEnabled(1, not is_year)
        except Exception:
            pass
        finally:
            self._set_busy(False)
    def show_reasons(self):
        """Show a quick explanation of the biggest changes (top drivers).
        Now shown in an exportable dialog (PDF/PNG) for professional reporting.
        """
        mode = self.cmb_mode.currentText().strip()
        if mode == "تحليل سنة كاملة":
            year = self.cmb_year.currentText().strip() or "-"
            self._show_exportable_dialog(
                title="سبب الزيادة",
                header=f"تحليل سنة كاملة ({year})",
                body="في وضع تحليل سنة كاملة، استخدم الرسم لملاحظة الشهور الأعلى ثم قارن شهرين للحصول على تفاصيل البنود/الفروع/الموظفين."
            )
            return
        month_a, month_a_to, month_b, month_b_to = self._resolve_mode_periods()
        label_a = self._selection_label("a", month_a, month_a_to)
        label_b = self._selection_label("b", month_b, month_b_to)
        branch = self.cmb_branch.currentText().strip() or "الكل"
        category = self._category_key()
        a = self._payroll_totals_for_months(self._selected_or_range_months("a", month_a, month_a_to), branch=branch, category=category)
        b = self._payroll_totals_for_months(self._selected_or_range_months("b", month_b, month_b_to), branch=branch, category=category)
        drivers = [
            ("صافي المرتبات", float(b.get("صافي المرتبات", 0.0)) - float(a.get("صافي المرتبات", 0.0))),
            ("التطبيقات", float(b.get("التطبيقات", 0.0)) - float(a.get("التطبيقات", 0.0))),
            ("عمولة فوري", float(b.get("عمولة فوري", 0.0)) - float(a.get("عمولة فوري", 0.0))),
            ("سلف يومية", float(b.get("سلف يومية", 0.0)) - float(a.get("سلف يومية", 0.0))),
            ("سلف يوم 20", float(b.get("سلف يوم 20", 0.0)) - float(a.get("سلف يوم 20", 0.0))),
            ("تأمينات", float(b.get("تأمينات", 0.0)) - float(a.get("تأمينات", 0.0))),
            ("صندوق الزمالة", float(b.get("صندوق الزمالة", 0.0)) - float(a.get("صندوق الزمالة", 0.0))),
        ]
        drivers.sort(key=lambda x: abs(x[1]), reverse=True)
        bd = self._branch_deltas_for_month_lists(self._selected_or_range_months("a", month_a, month_a_to), self._selected_or_range_months("b", month_b, month_b_to), category=category)
        top_br = bd[:5]
        lines = []
        lines.append(f"الفلاتر: الفرع={branch} | الفئة={self.cmb_category.currentText().strip()}")
        lines.append(f"الفترة: {label_a} ↔ {label_b}")
        lines.append("")
        lines.append("أكبر أسباب التغير (Top 5 بنود):")
        for k, d in drivers[:5]:
            sign = "+" if d >= 0 else "-"
            lines.append(f" - {k}: {sign}{_fmt_money(abs(d))}")
        lines.append("")
        lines.append("أكثر الفروع تأثيرًا (Top 5):")
        for br, va, vb in top_br:
            d = float(vb) - float(va)
            sign = "+" if d >= 0 else "-"
            lines.append(f" - {br}: {sign}{_fmt_money(abs(d))}")
        body = "\n".join(lines)
        header = f"{label_a} ↔ {label_b} | الفرع: {branch} | الفئة: {self.cmb_category.currentText().strip()}"
        self._show_exportable_dialog(title="سبب الزيادة", header=header, body=body)
    def _on_adv_job_changed(self):
        try:
            if hasattr(self, "lbl_status"):
                t = (self.cmb_adv_job.currentText() or "الكل").strip()
                self.lbl_status.setText(f"تم اختيار الوظيفة: {t} — اضغط تحليل أو انتظر التحديث.")
            # تحديث آمن وفوري داخل تحليل المرتبات فقط
            self.analyze()
        except Exception:
            pass
    def _selected_adv_job(self) -> Optional[str]:
        try:
            if hasattr(self, "cmb_adv_job"):
                t = (self.cmb_adv_job.currentText() or "").strip()
                return None if (not t or t == "الكل") else t
        except Exception:
            pass
        return None
    def _role_reason_text(self, row: dict) -> str:
        try:
            base = float(row.get('base', 0.0) or 0.0)
            net = float(row.get('net', 0.0) or 0.0)
            apps = float(row.get('apps', 0.0) or 0.0)
            carried = float(row.get('carried', 0.0) or 0.0)
            installment = float(row.get('installment', 0.0) or 0.0)
            actual_total = float(row.get('actual_total', 0.0) or 0.0)
            diff = actual_total - base
            parts = []
            net_gap = net - base
            if net_gap > 0.01:
                parts.append(f"صافي أعلى من الأساسي { _fmt_money(net_gap) }")
            elif net_gap < -0.01:
                parts.append(f"صافي أقل من الأساسي { _fmt_money(abs(net_gap)) } (غيابات/خصومات)")
            if apps > 0.01:
                parts.append(f"تطبيقات { _fmt_money(apps) }")
            if carried > 0.01:
                parts.append(f"سلف مرحلة { _fmt_money(carried) }")
            if installment > 0.01:
                parts.append(f"دفعة قسط { _fmt_money(installment) }")
            if not parts:
                parts.append("لا يوجد فرق مؤثر" if abs(diff) < 0.01 else ("زيادة غير مصنفة" if diff > 0 else "نقص غير مصنف"))
            return " + ".join(parts)
        except Exception:
            return "-"
    def _compare_reason_text(self, a: dict, b: dict) -> str:
        try:
            pieces = []
            app_delta = float(b.get('apps',0.0) or 0.0) - float(a.get('apps',0.0) or 0.0)
            if abs(app_delta) > 0.01:
                pieces.append(("زيادة تطبيقات" if app_delta > 0 else "انخفاض تطبيقات") + f" { _fmt_money(abs(app_delta)) }")
            net_delta = float(b.get('net',0.0) or 0.0) - float(a.get('net',0.0) or 0.0)
            if abs(net_delta) > 0.01:
                pieces.append(("صافي أعلى" if net_delta > 0 else "صافي أقل (غيابات/خصومات)") + f" { _fmt_money(abs(net_delta)) }")
            carried_delta = float(b.get('carried',0.0) or 0.0) - float(a.get('carried',0.0) or 0.0)
            if abs(carried_delta) > 0.01:
                pieces.append(("زيادة سلف مرحلة" if carried_delta > 0 else "انخفاض سلف مرحلة") + f" { _fmt_money(abs(carried_delta)) }")
            inst_delta = float(b.get('installment',0.0) or 0.0) - float(a.get('installment',0.0) or 0.0)
            if abs(inst_delta) > 0.01:
                pieces.append(("زيادة أقساط" if inst_delta > 0 else "انخفاض أقساط") + f" { _fmt_money(abs(inst_delta)) }")
            return " + ".join(pieces) if pieces else "ثبات تقريبي"
        except Exception:
            return "-"
    # ---------------- Advanced payroll analytics (additive tab) ----------------
    def _build_advanced_payroll_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        self.adv_info = QLabel("التحليل المطور يدعم مقارنة شهر واحد أو فترة من عدة شهور في كل جانب، مع فلتر وظيفة وتصدير كامل لكل الجداول.")
        self.adv_info.setStyleSheet("color:#444; font-weight:600;")
        root.addWidget(self.adv_info)
        adv_filter_row = QHBoxLayout()
        adv_filter_row.setSpacing(8)
        self.cmb_adv_job = QComboBox()
        self.cmb_adv_job.addItem("الكل")
        self.cmb_adv_job.setMinimumHeight(32)
        self.cmb_adv_job.setMinimumWidth(220)
        self.cmb_adv_job.currentIndexChanged.connect(lambda *_: self._on_adv_job_changed())
        adv_filter_row.addWidget(QLabel("الوظيفة:"))
        adv_filter_row.addWidget(self.cmb_adv_job)
        adv_filter_row.addStretch(1)
        root.addLayout(adv_filter_row)
        self.adv_tabs = QTabWidget()
        root.addWidget(self.adv_tabs, 1)
        # Summary tab
        self.tab_adv_summary = QWidget(); sv = QVBoxLayout(self.tab_adv_summary)
        sv.addWidget(self._build_tab_period_bar())
        kpis = QHBoxLayout(); kpis.setSpacing(8)
        self.kpi_total = self._make_kpi_card("إجمالي الرواتب", "0.00")
        self.kpi_count = self._make_kpi_card("عدد الموظفين", "0")
        self.kpi_top = self._make_kpi_card("أعلى موظف", "-")
        self.kpi_avg = self._make_kpi_card("متوسط الموظف", "0.00")
        for w in [self.kpi_total, self.kpi_count, self.kpi_top, self.kpi_avg]:
            kpis.addWidget(w, 1)
        sv.addLayout(kpis)
        self.adv_chart_summary = self._make_chart_view("ملخص الفروع حسب إجمالي الرواتب")
        sv.addWidget(self.adv_chart_summary, 1)
        self.tbl_adv_summary = QTableWidget(0, 7)
        self.tbl_adv_summary.setHorizontalHeaderLabels(["الفرع", "إجمالي الرواتب", "عدد الموظفين", "أعلى موظف", "مبلغ أعلى موظف", "نسبة من الفرع", "نسبة من الإجمالي"])
        self._style_table(self.tbl_adv_summary, stretch_cols=[0,3], resize_cols=[1,2,4,5,6])
        sv.addWidget(self.tbl_adv_summary, 1)
        self.adv_tabs.addTab(self.tab_adv_summary, "الملخص الحالي")
        # Top 3 tab
        self.tab_adv_top3 = QWidget(); tv = QVBoxLayout(self.tab_adv_top3)
        tv.addWidget(self._build_tab_period_bar())
        self.adv_chart_top3 = self._make_chart_view("أفضل 3 موظفين")
        tv.addWidget(self.adv_chart_top3, 1)
        self.tbl_adv_top3 = QTableWidget(0, 7)
        self.tbl_adv_top3.setHorizontalHeaderLabels(["الترتيب", "الموظف", "الفرع", "المبلغ", "صافي المرتب", "التطبيقات", "نسبة من الإجمالي"])
        self._style_table(self.tbl_adv_top3, stretch_cols=[1,2], resize_cols=[0,3,4,5,6])
        tv.addWidget(self.tbl_adv_top3, 1)
        self.adv_tabs.addTab(self.tab_adv_top3, "أفضل 3")
        # All employees tab
        self.tab_adv_all = QWidget(); av = QVBoxLayout(self.tab_adv_all)
        av.addWidget(self._build_tab_period_bar())
        self.adv_chart_all = self._make_chart_view("كل الموظفين من الأعلى إلى الأقل")
        av.addWidget(self.adv_chart_all, 1)
        self.tbl_adv_all = QTableWidget(0, 8)
        self.tbl_adv_all.setHorizontalHeaderLabels(["الترتيب", "الكود", "الموظف", "الفرع", "المبلغ", "صافي المرتب", "التطبيقات", "نسبة من الإجمالي"])
        self._style_table(self.tbl_adv_all, stretch_cols=[2,3], resize_cols=[0,1,4,5,6,7])
        av.addWidget(self.tbl_adv_all, 1)
        self.adv_tabs.addTab(self.tab_adv_all, "كل الموظفين")
        # Month compare tab
        self.tab_adv_compare = QWidget(); cv = QVBoxLayout(self.tab_adv_compare)
        cv.addWidget(self._build_tab_period_bar())
        cmpk = QHBoxLayout(); cmpk.setSpacing(8)
        self.cmp_total_a = self._make_kpi_card("إجمالي شهر 1", "0.00")
        self.cmp_total_b = self._make_kpi_card("إجمالي شهر 2", "0.00")
        self.cmp_delta = self._make_kpi_card("الفرق", "0.00")
        self.cmp_pct = self._make_kpi_card("معدل الزيادة", "0.00%")
        for w in [self.cmp_total_a, self.cmp_total_b, self.cmp_delta, self.cmp_pct]:
            cmpk.addWidget(w,1)
        cv.addLayout(cmpk)
        charts = QHBoxLayout(); charts.setSpacing(8)
        self.adv_chart_cmp_branches = self._make_chart_view("مقارنة الفروع بين الفترتين")
        self.adv_chart_cmp_emps = self._make_chart_view("مقارنة الموظفين بين الفترتين")
        charts.addWidget(self.adv_chart_cmp_branches,1)
        charts.addWidget(self.adv_chart_cmp_emps,1)
        cv.addLayout(charts,1)
        self.tbl_adv_cmp_branches = QTableWidget(0,6)
        self.tbl_adv_cmp_branches.setHorizontalHeaderLabels(["الفرع", "شهر 1", "شهر 2", "الفرق", "%", "عدد الموظفين"])
        self._style_table(self.tbl_adv_cmp_branches, stretch_cols=[0], resize_cols=[1,2,3,4,5])
        self.tbl_adv_cmp_emps = QTableWidget(0,7)
        self.tbl_adv_cmp_emps.setHorizontalHeaderLabels(["الترتيب", "الموظف", "الفرع", "شهر 1", "شهر 2", "الفرق", "%"])
        self._style_table(self.tbl_adv_cmp_emps, stretch_cols=[1,2], resize_cols=[0,3,4,5,6])
        cv.addWidget(self.tbl_adv_cmp_branches, 1)
        cv.addWidget(self.tbl_adv_cmp_emps, 1)
        self.adv_tabs.addTab(self.tab_adv_compare, "مقارنة الشهور/الفترات")
        # Insights tab
        self.tab_adv_insights = QWidget(); iv = QVBoxLayout(self.tab_adv_insights)
        iv.addWidget(self._build_tab_period_bar())
        ik = QHBoxLayout(); ik.setSpacing(8)
        self.ins_kpi_up = self._make_kpi_card("أعلى زيادة", "-")
        self.ins_kpi_down = self._make_kpi_card("أعلى نقص", "-")
        self.ins_kpi_branch = self._make_kpi_card("أكثر فرع فرقًا", "-")
        self.ins_kpi_job = self._make_kpi_card("أكثر وظيفة فرقًا", "-")
        for w in [self.ins_kpi_up, self.ins_kpi_down, self.ins_kpi_branch, self.ins_kpi_job]:
            ik.addWidget(w,1)
        iv.addLayout(ik)
        self.ins_chart = self._make_chart_view("أهم فروقات المرتبات")
        iv.addWidget(self.ins_chart, 1)
        self.tbl_adv_insights = QTableWidget(0, 9)
        self.tbl_adv_insights.setHorizontalHeaderLabels(["النوع", "الاسم", "الفرع", "الأساسي", "الفعلي", "الفرق", "%", "شدة التأثير", "السبب الذكي"])
        self._style_table(self.tbl_adv_insights, stretch_cols=[1,2,8], resize_cols=[0,3,4,5,6,7])
        iv.addWidget(self.tbl_adv_insights, 1)
        self.adv_tabs.addTab(self.tab_adv_insights, "Insights")
        # Applications analytics tab
        self.tab_adv_apps = QWidget(); apv = QVBoxLayout(self.tab_adv_apps)
        apv.addWidget(self._build_tab_period_bar())
        apps_kpis = QHBoxLayout(); apps_kpis.setSpacing(8)
        self.apps_kpi_total = self._make_kpi_card("إجمالي التطبيقات", "0.00")
        self.apps_kpi_top_branch = self._make_kpi_card("أعلى فرع", "-")
        self.apps_kpi_top_emp = self._make_kpi_card("أعلى موظف", "-")
        self.apps_kpi_avg = self._make_kpi_card("متوسط الموظف", "0.00")
        for w in [self.apps_kpi_total, self.apps_kpi_top_branch, self.apps_kpi_top_emp, self.apps_kpi_avg]:
            apps_kpis.addWidget(w,1)
        apv.addLayout(apps_kpis)
        app_charts = QHBoxLayout(); app_charts.setSpacing(8)
        self.adv_chart_apps_branches = self._make_chart_view("التطبيقات حسب الفروع")
        self.adv_chart_apps_emps = self._make_chart_view("أعلى الموظفين تطبيقات")
        app_charts.addWidget(self.adv_chart_apps_branches,1)
        app_charts.addWidget(self.adv_chart_apps_emps,1)
        apv.addLayout(app_charts,1)
        self.tbl_adv_apps_summary = QTableWidget(0,6)
        self.tbl_adv_apps_summary.setHorizontalHeaderLabels(["الفرع", "إجمالي التطبيقات", "عدد الموظفين", "أعلى موظف", "مبلغ أعلى موظف", "نسبة من الإجمالي"])
        self._style_table(self.tbl_adv_apps_summary, stretch_cols=[0,3], resize_cols=[1,2,4,5])
        self.tbl_adv_apps_all = QTableWidget(0,7)
        self.tbl_adv_apps_all.setHorizontalHeaderLabels(["الترتيب", "الكود", "الموظف", "الفرع", "مبلغ التطبيقات", "عدد الشهور", "نسبة من الإجمالي"])
        self._style_table(self.tbl_adv_apps_all, stretch_cols=[2,3], resize_cols=[0,1,4,5,6])
        self.tbl_adv_apps_cmp_branches = QTableWidget(0,5)
        self.tbl_adv_apps_cmp_branches.setHorizontalHeaderLabels(["الفرع", "فترة 1", "فترة 2", "الفرق", "%"])
        self._style_table(self.tbl_adv_apps_cmp_branches, stretch_cols=[0], resize_cols=[1,2,3,4])
        self.tbl_adv_apps_cmp_emps = QTableWidget(0,7)
        self.tbl_adv_apps_cmp_emps.setHorizontalHeaderLabels(["الترتيب", "الموظف", "الفرع", "فترة 1", "فترة 2", "الفرق", "%"])
        self._style_table(self.tbl_adv_apps_cmp_emps, stretch_cols=[1,2], resize_cols=[0,3,4,5,6])
        apv.addWidget(self.tbl_adv_apps_summary,1)
        apv.addWidget(self.tbl_adv_apps_all,1)
        apv.addWidget(self.tbl_adv_apps_cmp_branches,1)
        apv.addWidget(self.tbl_adv_apps_cmp_emps,1)
        self.adv_tabs.addTab(self.tab_adv_apps, "تحليل التطبيقات")
        # Job roles analytics tab
        self.tab_adv_roles = QWidget(); rv = QVBoxLayout(self.tab_adv_roles)
        rv.addWidget(self._build_tab_period_bar())
        roles_kpis = QHBoxLayout(); roles_kpis.setSpacing(8)
        self.roles_kpi_total = self._make_kpi_card("إجمالي المصروف للوظائف", "0.00")
        self.roles_kpi_count = self._make_kpi_card("عدد مجموعات الوظائف", "0")
        self.roles_kpi_top = self._make_kpi_card("أعلى وظيفة/فرع", "-")
        self.roles_kpi_emps = self._make_kpi_card("إجمالي الموظفين", "0")
        for w in [self.roles_kpi_total, self.roles_kpi_count, self.roles_kpi_top, self.roles_kpi_emps]:
            roles_kpis.addWidget(w, 1)
        rv.addLayout(roles_kpis)
        self.roles_chart = self._make_chart_view("أعلى الوظائف حسب الفعلي المصروف")
        rv.addWidget(self.roles_chart, 1)
        self.tbl_adv_roles = QTableWidget(0, 11)
        self.tbl_adv_roles.setHorizontalHeaderLabels(["الفرع", "الوظيفة", "عدد الموظفين", "إجمالي الأساسي", "الفعلي المصروف", "التطبيقات", "سلف مرحلة", "دفعة قسط", "الإجمالي الفعلي", "نسبة من الإجمالي", "سبب الفرق"])
        self._style_table(self.tbl_adv_roles, stretch_cols=[0,1,10], resize_cols=[2,3,4,5,6,7,8,9])
        rv.addWidget(self.tbl_adv_roles, 1)
        self.tbl_adv_roles_cmp = QTableWidget(0, 8)
        self.tbl_adv_roles_cmp.setHorizontalHeaderLabels(["الفرع", "الوظيفة", "فترة 1", "فترة 2", "الفرق", "%", "عدد الموظفين", "سبب الفرق"])
        self._style_table(self.tbl_adv_roles_cmp, stretch_cols=[0,1,7], resize_cols=[2,3,4,5,6])
        rv.addWidget(self.tbl_adv_roles_cmp, 1)
        self.adv_tabs.addTab(self.tab_adv_roles, "تحليل الوظائف")
        return page
    def _build_tab_period_bar(self) -> QFrame:
        box = QFrame()
        box.setStyleSheet("QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #f8fbff, stop:1 #eef8fb);border:1px solid #d5e6ef;border-radius:14px;} QPushButton{padding:6px 12px;border-radius:10px;}")
        h = QHBoxLayout(box)
        h.setContentsMargins(10, 8, 10, 8)
        self.lbl_period_bar = QLabel("الاختيار الحالي من الشريط العلوي — اضغط تحديث التحليل بعد تعديل الفلاتر.")
        self.lbl_period_bar.setWordWrap(True)
        self.lbl_period_bar.setStyleSheet("color:#475569;")
        btn_run = QPushButton("تحديث التحليل")
        btn_run.setMinimumHeight(32)
        btn_run.setStyleSheet("QPushButton{padding:6px 14px;font-size:11pt;}")
        btn_run.clicked.connect(self.analyze)
        h.addWidget(btn_run)
        h.addWidget(self.lbl_period_bar, 1)
        return box
    def _make_kpi_card(self, title: str, value: str) -> QFrame:
        box = QFrame()
        box.setObjectName("analyticsKpiCard")
        box.setStyleSheet(
            "QFrame#analyticsKpiCard{"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #ffffff, stop:0.70 #f8fbff, stop:1 #eef9fb);"
            "border:1px solid #a9dbe2;border-radius:22px;}"
            "QFrame#analyticsKpiCard QLabel{color:#0f172a;}"
        )
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        header = QFrame()
        header.setStyleSheet(
            "QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #157c86, stop:1 #0e626e);"
            "border-top-left-radius:22px;border-top-right-radius:22px;"
            "border-bottom:1px solid #0f766e;}"
        )
        hv = QHBoxLayout(header)
        hv.setContentsMargins(14, 8, 14, 8)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("font-size:11px;color:#ecfeff;font-weight:800;")
        hv.addWidget(lbl_t)
        hv.addStretch(1)
        body = QFrame()
        body.setStyleSheet("QFrame{background:transparent;border:none;}")
        bv = QVBoxLayout(body)
        bv.setContentsMargins(14, 12, 14, 14)
        lbl_hint = QLabel("مؤشر سريع")
        lbl_hint.setStyleSheet("font-size:10px;color:#0f766e;font-weight:700;")
        lbl_v = QLabel(value)
        lbl_v.setStyleSheet("font-size:20px;font-weight:900;color:#0f172a;")
        lbl_v.setAlignment(Qt.AlignCenter)
        lbl_v.setWordWrap(True)
        bv.addWidget(lbl_hint)
        bv.addWidget(lbl_v)
        box._header = header
        box._hint = lbl_hint
        box._title = lbl_t
        box._value = lbl_v
        v.addWidget(header)
        v.addWidget(body)
        self._apply_soft_shadow(box, blur=22, offset_y=4)
        return box
    def _set_kpi(self, box: QFrame, value: str):
        try:
            text = str(value)
            box._value.setText(text)
            if hasattr(box, '_hint'):
                box._hint.setText('قراءة سريعة' if text not in ('', '-', '0', '0.00', '0.00%') else 'لا توجد بيانات')
        except Exception:
            pass
    def _style_table(self, tbl: QTableWidget, stretch_cols=None, resize_cols=None):
        stretch_cols = stretch_cols or []
        resize_cols = resize_cols or []
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectRows)
        hh = tbl.horizontalHeader()
        for c in stretch_cols:
            hh.setSectionResizeMode(c, QHeaderView.Stretch)
        for c in resize_cols:
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
    def _category_matches(self, value: Optional[str], category: Optional[str]) -> bool:
        v = str(value or '').strip()
        if not category:
            return True
        if category == "normal":
            return v in ('', 'normal', 'عادي', 'normal ')
        return v == category
    def _month_end_date(self, month: str):
        try:
            return datetime.strptime(f"{month}-01", "%Y-%m-%d").date().replace(day=28) + timedelta(days=4)
        except Exception:
            return None
    def _month_last_day(self, month: str):
        try:
            first = datetime.strptime(f"{month}-01", "%Y-%m-%d").date()
            nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
            return nxt - timedelta(days=1)
        except Exception:
            return None
    def _is_stale_inactive_for_month(self, session, employee_id: int, month: str, has_activity: bool) -> bool:
        """Exclude employees who became inactive and stayed without any payroll activity for 2+ months.
        Safe analytics-only rule:
        - if there is real activity in the month, keep the employee
        - if employee is active now, keep
        - if employee became inactive on/before target month and has been inactive for >= 60 days by month-end, exclude
        """
        try:
            if has_activity:
                return False
            emp = session.get(Employee, int(employee_id))
            if not emp or bool(getattr(emp, 'is_active', True)):
                return False
            month_end = self._month_last_day(month)
            if not month_end:
                return False
            hist = session.execute(
                select(EmployeeStatusHistory.changed_at, EmployeeStatusHistory.new_is_active)
                .where(EmployeeStatusHistory.employee_id == int(employee_id))
                .order_by(EmployeeStatusHistory.changed_at.desc())
            ).all()
            inactive_since = None
            for changed_at, new_state in hist:
                if not bool(new_state):
                    try:
                        d = changed_at.date() if hasattr(changed_at, 'date') else changed_at
                    except Exception:
                        d = changed_at
                    if d and d <= month_end:
                        inactive_since = d
                        break
            if inactive_since is None:
                return False
            return (month_end - inactive_since).days >= 60
        except Exception:
            return False
    def _employee_month_financial_rows(self, month: str, branch: Optional[str], category: Optional[str], job: Optional[str] = None):
        with self.session_factory() as s:
            line_q = (
                select(
                    PayrollLine.employee_id,
                    Employee.code,
                    Employee.name,
                    Employee.branch,
                    Employee.job_title,
                    Employee.is_active,
                    PayrollLine.branch_snapshot,
                    PayrollLine.job_title_snapshot,
                    PayrollLine.base_salary,
                    PayrollLine.net_salary,
                    PayrollLine.app_amount,
                    PayrollLine.total_due,
                    PayrollLine.total_due_with_commission,
                    PayrollLine.advances_total,
                    PayrollLine.insurance_deduction,
                    PayrollLine.fellowship,
                    PayrollLine.deduction_days,
                    PayrollLine.category,
                    PayrollRun.category,
                    PayrollRun.id,
                )
                .join(Employee, Employee.id == PayrollLine.employee_id)
                .join(PayrollRun, PayrollRun.id == PayrollLine.payroll_run_id)
                .where(PayrollRun.month == month)
                .order_by(PayrollLine.employee_id.asc(), PayrollRun.id.desc(), PayrollLine.id.desc())
            )
            latest = {}
            for row in s.execute(line_q).all():
                (emp_id, code, name, emp_branch, emp_job, emp_is_active, branch_snap, job_snap, base_salary, net_salary,
                 app_amount, total_due, total_due_wc, advances_total, insurance, fellowship, deduction_days,
                 pl_cat, pr_cat, run_id) = row
                if emp_id in latest:
                    continue
                eff_branch = pick_effective_branch_name(branch_snap, emp_branch)
                if not eff_branch:
                    continue
                eff_job = str(job_snap or emp_job or 'غير محدد')
                if not self._branch_allowed(eff_branch):
                    continue
                if job and eff_job != job:
                    continue
                if not self._category_matches(pr_cat, category):
                    continue
                if not self._category_matches(pl_cat, category):
                    continue
                latest[int(emp_id)] = {
                    'employee_id': int(emp_id),
                    'code': str(code or ''),
                    'name': str(name or ''),
                    'branch': eff_branch,
                    'job': eff_job,
                    'net': float(net_salary or 0.0),
                    'apps': float(app_amount or 0.0),
                    'total_due': float(total_due or 0.0),
                    'total_due_with_commission': float(total_due_wc or 0.0),
                    'basic': float(base_salary or 0.0),
                    'advances_snapshot': float(advances_total or 0.0),
                    'insurance': float(insurance or 0.0),
                    'fellowship': float(fellowship or 0.0),
                    'deduction_days': float(deduction_days or 0.0),
                    'is_active': bool(emp_is_active),
                }
            adv_q = (
                select(
                    Advance.employee_id,
                    func.sum(case((Advance.kind == 'daily', Advance.amount), else_=0.0)),
                    func.sum(case((Advance.kind == 'day20', Advance.amount), else_=0.0)),
                    func.sum(func.coalesce(Advance.installment_deduction, 0.0)),
                )
                .select_from(Advance)
                .join(Employee, Employee.id == Advance.employee_id)
                .where(func.strftime('%Y-%m', Advance.day) == month)
                .group_by(Advance.employee_id)
            )
            adv_rows = {}
            for emp_id, daily_amt, day20_amt, inst_amt in s.execute(adv_q).all():
                if int(emp_id) not in latest:
                    continue
                adv_rows[int(emp_id)] = {
                    'adv_daily': float(daily_amt or 0.0),
                    'adv_day20': float(day20_amt or 0.0),
                    'installment': float(inst_amt or 0.0),
                }
            carried_created = {}
            cq = (
                select(CarriedLoan.employee_id, func.sum(CarriedLoan.original_amount))
                .where(CarriedLoan.created_month == month)
                .group_by(CarriedLoan.employee_id)
            )
            for emp_id, amt in s.execute(cq).all():
                if int(emp_id) in latest:
                    carried_created[int(emp_id)] = float(amt or 0.0)
            inst_q = (
                select(CarriedLoan.employee_id, func.sum(CarriedLoanInstallment.amount))
                .join(CarriedLoan, CarriedLoan.id == CarriedLoanInstallment.loan_id)
                .where(CarriedLoanInstallment.month == month)
                .group_by(CarriedLoan.employee_id)
            )
            carried_inst = {}
            for emp_id, amt in s.execute(inst_q).all():
                if int(emp_id) in latest:
                    carried_inst[int(emp_id)] = float(amt or 0.0)
        rows = []
        with self.session_factory() as s2:
            for emp_id, r in latest.items():
                adv = adv_rows.get(emp_id, {})
                adv_daily = float(adv.get('adv_daily', 0.0) or 0.0)
                adv_day20 = float(adv.get('adv_day20', 0.0) or 0.0)
                installment = float(adv.get('installment', 0.0) or 0.0)
                carried = float(carried_created.get(emp_id, 0.0) or 0.0)
                carried_inst_amt = float(carried_inst.get(emp_id, 0.0) or 0.0)
                actual_without_apps = float(r['net']) + adv_daily + adv_day20
                amount = actual_without_apps + float(r['apps'])
                has_activity = any(abs(float(v or 0.0)) > 0.01 for v in [
                    r.get('net', 0.0), r.get('apps', 0.0), adv_daily, adv_day20, carried, installment, carried_inst_amt
                ])
                if self._is_stale_inactive_for_month(s2, emp_id, month, has_activity):
                    continue
                row = dict(r)
                row.update({
                    'adv_daily': adv_daily,
                    'adv_day20': adv_day20,
                    'carried': carried,
                    'installment': max(installment, carried_inst_amt),
                    'actual_without_apps': actual_without_apps,
                    'amount': amount,
                    'actual_total': amount,
                    'advances': adv_daily + adv_day20,
                    'is_stale': (not has_activity and not bool(r.get('is_active', True))),
                })
                if row.get('is_stale'):
                    continue
                rows.append(row)
        rows.sort(key=lambda x: x['amount'], reverse=True)
        return rows
    def _employee_payroll_for_month(self, month: str, branch: Optional[str], category: Optional[str], job: Optional[str] = None):
        return self._employee_month_financial_rows(month, branch, category, job=job)
    def _branch_summary_from_employees(self, emps):
        d = defaultdict(lambda: {"amount":0.0, "count":0, "top_name":"-", "top_amount":0.0})
        total = sum(float(r.get("amount",0.0)) for r in emps)
        for r in emps:
            br = normalize_branch_name(r.get("branch") or "") or 'غير محدد'
            d[br]["amount"] += float(r["amount"])
            d[br]["count"] += 1
            if float(r["amount"]) >= float(d[br]["top_amount"]):
                d[br]["top_amount"] = float(r["amount"])
                d[br]["top_name"] = r["name"]
        rows = []
        for br, vals in d.items():
            rows.append({"branch": br, **vals, "pct": _fmt_pct(vals["amount"], total)})
        rows.sort(key=lambda x: x["amount"], reverse=True)
        return rows, total
    def _role_analytics_for_months(self, months: List[str], branch: Optional[str], category: Optional[str], job: Optional[str] = None):
        rows = self._employee_payroll_for_months(months, branch, category, job=job)
        agg = defaultdict(lambda: {'count':0,'base':0.0,'net':0.0,'apps':0.0,'carried':0.0,'installment':0.0,'actual_total':0.0})
        total_actual = 0.0
        for r in rows:
            key = (str(r.get('branch') or 'غير محدد'), str(r.get('job') or 'غير محدد'))
            cur = agg[key]
            cur['count'] += 1
            cur['base'] += float(r.get('basic', 0.0))
            cur['net'] += float(r.get('actual_without_apps', 0.0))
            cur['apps'] += float(r.get('apps', 0.0))
            cur['carried'] += float(r.get('carried', 0.0))
            cur['installment'] += float(r.get('installment', 0.0))
            cur['actual_total'] += float(r.get('amount', 0.0))
            total_actual += float(r.get('amount', 0.0))
        out=[]
        for (br, job_name), vals in agg.items():
            out.append({'branch': br, 'job': job_name, **vals})
        out.sort(key=lambda x: x['actual_total'], reverse=True)
        for r in out:
            r['pct'] = _fmt_pct(r['actual_total'], total_actual)
        return out, total_actual
    def _fill_simple_table(self, tbl: QTableWidget, data_rows):
        tbl.setRowCount(0)
        for rowvals in data_rows:
            r = tbl.rowCount(); tbl.insertRow(r)
            for c, val in enumerate(rowvals):
                it = QTableWidgetItem(str(val))
                it.setTextAlignment(Qt.AlignCenter)
                if c in (1,2):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tbl.setItem(r, c, it)
    def _render_horizontal_single_series_chart(self, view: QChartView, title: str, labels, values):
        vals = [float(v or 0.0) for v in values]
        labels = list(labels)
        self._clear_chart(view)
        chart = view.chart()
        self._apply_chart_theme(chart, title)
        series = QHorizontalBarSeries()
        barset = QBarSet(title)
        palette = [
            QColor('#0ea5e9'), QColor('#22c55e'), QColor('#f59e0b'), QColor('#ef4444'),
            QColor('#8b5cf6'), QColor('#14b8a6'), QColor('#f97316'), QColor('#3b82f6'),
            QColor('#84cc16'), QColor('#ec4899')
        ]
        for v in vals:
            barset.append(float(v or 0.0))
        barset.setColor(QColor('#0ea5e9'))
        barset.setBorderColor(QColor('#e2e8f0'))
        series.append(barset)
        chart.addSeries(series)
        ay = QBarCategoryAxis()
        ay.append(list(labels))
        ay.setLabelsBrush(QBrush(self._CHART_TEXT))
        ay.setGridLineVisible(False)
        ay.setLinePen(QPen(self._CHART_MUTED))
        ay.setLabelsFont(QFont("Tahoma", 10))
        chart.addAxis(ay, Qt.AlignLeft)
        series.attachAxis(ay)
        ax = QValueAxis()
        ax.setLabelFormat('%0.0f')
        self._style_value_axis(ax)
        chart.addAxis(ax, Qt.AlignBottom)
        series.attachAxis(ax)
        try:
            chart.legend().setVisible(False)
        except Exception:
            pass
    def _render_horizontal_double_series_chart(self, view: QChartView, title: str, labels, values_a, values_b, name_a, name_b):
        self._clear_chart(view)
        chart = view.chart()
        self._apply_chart_theme(chart, title)
        s = QHorizontalBarSeries()
        a = QBarSet(name_a); b = QBarSet(name_b)
        a.setColor(self._CHART_ACCENT_2); b.setColor(self._CHART_ACCENT_1)
        a.setBorderColor(QColor("#e2e8f0")); b.setBorderColor(QColor("#e2e8f0"))
        for v in values_a: a.append(float(v or 0.0))
        for v in values_b: b.append(float(v or 0.0))
        s.append(a); s.append(b); chart.addSeries(s)
        ay = QBarCategoryAxis()
        ay.append(list(labels))
        ay.setLabelsBrush(QBrush(self._CHART_TEXT))
        ay.setGridLineVisible(False)
        ay.setLinePen(QPen(self._CHART_MUTED))
        ay.setLabelsFont(QFont("Tahoma", 10))
        chart.addAxis(ay, Qt.AlignLeft)
        s.attachAxis(ay)
        ax = QValueAxis()
        ax.setLabelFormat("%0.0f")
        self._style_value_axis(ax)
        chart.addAxis(ax, Qt.AlignBottom)
        s.attachAxis(ax)
        try:
            chart.legend().setVisible(True)
        except Exception:
            pass
    def _render_single_series_chart(self, view: QChartView, title: str, labels, values, color=Qt.GlobalColor.darkCyan):
        vals = [float(v or 0.0) for v in values]
        labels = list(labels)
        use_donut = (1 <= len(vals) <= 5) and any(k in title for k in ['أفضل', 'Top', 'أهم'])
        if use_donut:
            center = _fmt_money(sum(vals)) if vals else ''
            self._render_donut_chart(view, title, labels, vals, center)
            return
        self._clear_chart(view)
        chart = view.chart()
        self._apply_chart_theme(chart, title)
        series = QBarSeries()
        palette = [
            QColor('#0ea5e9'), QColor('#22c55e'), QColor('#f59e0b'), QColor('#ef4444'),
            QColor('#8b5cf6'), QColor('#14b8a6'), QColor('#f97316'), QColor('#3b82f6'),
            QColor('#84cc16'), QColor('#ec4899')
        ]
        count = len(vals)
        for idx, (label, val) in enumerate(zip(labels, vals)):
            bs = QBarSet(str(label))
            bs.setColor(palette[idx % len(palette)])
            bs.setBorderColor(QColor('#e2e8f0'))
            for j in range(count):
                bs.append(val if j == idx else 0.0)
            series.append(bs)
        chart.addSeries(series)
        ax = QBarCategoryAxis(); ax.append(labels)
        self._style_category_axis(ax)
        chart.addAxis(ax, Qt.AlignBottom); series.attachAxis(ax)
        ay = QValueAxis(); ay.setLabelFormat('%0.0f')
        self._style_value_axis(ay)
        chart.addAxis(ay, Qt.AlignLeft); series.attachAxis(ay)
        try:
            chart.legend().setVisible(False)
        except Exception:
            pass
    def _render_double_series_chart(self, view: QChartView, title: str, labels, values_a, values_b, name_a, name_b):
        self._clear_chart(view)
        chart = view.chart()
        self._apply_chart_theme(chart, title)
        s = QBarSeries()
        a = QBarSet(name_a); b = QBarSet(name_b)
        a.setColor(self._CHART_ACCENT_2); b.setColor(self._CHART_ACCENT_1)
        a.setBorderColor(QColor("#e2e8f0")); b.setBorderColor(QColor("#e2e8f0"))
        for v in values_a: a.append(float(v or 0.0))
        for v in values_b: b.append(float(v or 0.0))
        s.append(a); s.append(b); chart.addSeries(s)
        ax = QBarCategoryAxis(); ax.append(list(labels))
        self._style_category_axis(ax)
        chart.addAxis(ax, Qt.AlignBottom); s.attachAxis(ax)
        ay = QValueAxis(); ay.setLabelFormat("%0.0f")
        self._style_value_axis(ay)
        chart.addAxis(ay, Qt.AlignLeft); s.attachAxis(ay)
    def _employee_apps_for_months(self, months: List[str], branch: Optional[str], category: Optional[str], job: Optional[str] = None):
        rows = self._employee_payroll_for_months(months, branch, category, job=job)
        out = []
        for r in rows:
            out.append({
                'code': r.get('code',''),
                'name': r.get('name',''),
                'branch': r.get('branch','غير محدد'),
                'apps': float(r.get('apps',0.0) or 0.0),
                'month_count': len(months),
            })
        out.sort(key=lambda x: x['apps'], reverse=True)
        return out
    def _branch_apps_summary_from_employees(self, emps):
        d = defaultdict(lambda: {'apps':0.0, 'count':0, 'top_name':'-', 'top_apps':0.0})
        total = sum(float(r.get('apps',0.0)) for r in emps)
        for r in emps:
            br = r.get('branch') or 'غير محدد'
            d[br]['apps'] += float(r.get('apps',0.0) or 0.0)
            d[br]['count'] += 1
            if float(r.get('apps',0.0) or 0.0) >= float(d[br]['top_apps']):
                d[br]['top_apps'] = float(r.get('apps',0.0) or 0.0)
                d[br]['top_name'] = r.get('name') or '-'
        rows = []
        for br, vals in d.items():
            rows.append({'branch': br, **vals, 'pct': _fmt_pct(vals['apps'], total)})
        rows.sort(key=lambda x: x['apps'], reverse=True)
        return rows, total
    def _refresh_apps_analytics(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: str, category: Optional[str]):
        months_a = self._selected_or_range_months('a', month_a, month_a_to)
        months_b = self._selected_or_range_months('b', month_b, month_b_to)
        job = self._selected_adv_job()
        current = self._employee_apps_for_months(months_b, branch, category, job=job)
        summary_rows, total_current = self._branch_apps_summary_from_employees(current)
        top_branch = summary_rows[0] if summary_rows else None
        top_emp = current[0] if current else None
        self._set_kpi(self.apps_kpi_total, _fmt_money(total_current))
        self._set_kpi(self.apps_kpi_top_branch, f"{top_branch['branch']} — {_fmt_money(top_branch['apps'])}" if top_branch else '-')
        self._set_kpi(self.apps_kpi_top_emp, f"{top_emp['name']} — {_fmt_money(top_emp['apps'])}" if top_emp else '-')
        self._set_kpi(self.apps_kpi_avg, _fmt_money(total_current / len(current)) if current else '0.00')
        self._render_single_series_chart(self.adv_chart_apps_branches, 'التطبيقات حسب الفروع', [r['branch'] for r in summary_rows[:8]], [r['apps'] for r in summary_rows[:8]], Qt.GlobalColor.darkRed)
        self._render_single_series_chart(self.adv_chart_apps_emps, 'أعلى الموظفين تطبيقات', [r['name'] for r in current[:10]], [r['apps'] for r in current[:10]], Qt.GlobalColor.darkCyan)
        self._fill_simple_table(self.tbl_adv_apps_summary, [
            [r['branch'], _fmt_money(r['apps']), r['count'], r['top_name'], _fmt_money(r['top_apps']), r['pct']]
            for r in summary_rows
        ])
        self._fill_simple_table(self.tbl_adv_apps_all, [
            [i+1, r['code'], r['name'], r['branch'], _fmt_money(r['apps']), r['month_count'], _fmt_pct(r['apps'], total_current)]
            for i, r in enumerate(current)
        ])
        prev = self._employee_apps_for_months(months_a, branch, category, job=job)
        prev_map = {r['code'] or f"NO::{r['name']}::{r['branch']}": r for r in prev}
        curr_map = {r['code'] or f"NO::{r['name']}::{r['branch']}": r for r in current}
        codes = set(prev_map) | set(curr_map)
        emp_cmp = []
        for code in codes:
            a = prev_map.get(code, {'name':'','branch':'غير محدد','apps':0.0})
            b = curr_map.get(code, {'name':'','branch':'غير محدد','apps':0.0})
            delta = float(b.get('apps',0.0)) - float(a.get('apps',0.0))
            emp_cmp.append({
                'name': b.get('name') or a.get('name') or '',
                'branch': b.get('branch') or a.get('branch') or 'غير محدد',
                'a': float(a.get('apps',0.0)), 'b': float(b.get('apps',0.0)), 'delta': delta, 'pct': _fmt_pct(delta, a.get('apps',0.0) or 0.0)
            })
        emp_cmp.sort(key=lambda x: abs(x['delta']), reverse=True)
        prev_summary, _ = self._branch_apps_summary_from_employees(prev)
        prev_branch_map = {r['branch']: r for r in prev_summary}
        curr_branch_map = {r['branch']: r for r in summary_rows}
        branches = sorted(set(prev_branch_map) | set(curr_branch_map))
        branch_cmp_rows = []
        for br in branches:
            a = float(prev_branch_map.get(br, {}).get('apps', 0.0))
            b = float(curr_branch_map.get(br, {}).get('apps', 0.0))
            branch_cmp_rows.append([br, _fmt_money(a), _fmt_money(b), _fmt_money(b-a), _fmt_pct(b-a, a)])
        branch_cmp_rows.sort(key=lambda row: abs(float(str(row[3]).replace(',',''))), reverse=True)
        self._fill_simple_table(self.tbl_adv_apps_cmp_branches, branch_cmp_rows)
        self._fill_simple_table(self.tbl_adv_apps_cmp_emps, [
            [i+1, r['name'], r['branch'], _fmt_money(r['a']), _fmt_money(r['b']), _fmt_money(r['delta']), r['pct']]
            for i, r in enumerate(emp_cmp[:25])
        ])
    def _refresh_roles_analytics(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: str, category: Optional[str]):
        months_a = self._selected_or_range_months("a", month_a, month_a_to)
        months_b = self._selected_or_range_months("b", month_b, month_b_to)
        job = self._selected_adv_job()
        current, total_current = self._role_analytics_for_months(months_b, branch, category, job=job)
        prev, total_prev = self._role_analytics_for_months(months_a, branch, category, job=job)
        prev_map = {(r['branch'], r['job']): r for r in prev}
        curr_map = {(r['branch'], r['job']): r for r in current}
        keys = set(prev_map) | set(curr_map)
        cmp_rows=[]
        for key in keys:
            a = prev_map.get(key, {'actual_total':0.0,'count':0})
            b = curr_map.get(key, {'actual_total':0.0,'count':0})
            delta = float(b.get('actual_total',0.0)) - float(a.get('actual_total',0.0))
            cmp_rows.append([key[0], key[1], _fmt_money(a.get('actual_total',0.0)), _fmt_money(b.get('actual_total',0.0)), _fmt_money(delta), _fmt_pct(delta, a.get('actual_total',0.0) or 0.0), int(b.get('count',0) or a.get('count',0) or 0), self._compare_reason_text(a, b)])
        cmp_rows.sort(key=lambda r: abs(float(str(r[4]).replace(',',''))), reverse=True)
        self._set_kpi(self.roles_kpi_total, _fmt_money(total_current))
        self._set_kpi(self.roles_kpi_count, str(len(current)))
        self._set_kpi(self.roles_kpi_top, f"{current[0]['branch']} / {current[0]['job']}" if current else '-')
        self._set_kpi(self.roles_kpi_emps, str(sum(int(r['count']) for r in current)))
        self._render_single_series_chart(self.roles_chart, 'أعلى الوظائف حسب الفعلي المصروف', [f"{r['branch']} / {r['job']}" for r in current[:8]], [r['actual_total'] for r in current[:8]], Qt.GlobalColor.darkGreen)
        self._fill_simple_table(self.tbl_adv_roles, [[r['branch'], r['job'], r['count'], _fmt_money(r['base']), _fmt_money(r['net']), _fmt_money(r['apps']), _fmt_money(r['carried']), _fmt_money(r['installment']), _fmt_money(r['actual_total']), r['pct'], self._role_reason_text(r)] for r in current])
        self._fill_simple_table(self.tbl_adv_roles_cmp, cmp_rows)
    def _refresh_advanced(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: str, category: Optional[str]):
        label_a = self._selection_label("a", month_a, month_a_to)
        label_b = self._selection_label("b", month_b, month_b_to)
        job = self._selected_adv_job()
        current = self._employee_payroll_for_months(self._selected_or_range_months("b", month_b, month_b_to), branch, category, job=job)
        summary_rows, total_current = self._branch_summary_from_employees(current)
        self._set_kpi(self.kpi_total, _fmt_money(total_current))
        self._set_kpi(self.kpi_count, str(len(current)))
        self._set_kpi(self.kpi_top, f"{current[0]['name']} — {_fmt_money(current[0]['amount'])}" if current else '-')
        self._set_kpi(self.kpi_avg, _fmt_money(total_current / len(current)) if current else '0.00')
        self._render_single_series_chart(self.adv_chart_summary, 'ملخص الفروع حسب إجمالي الرواتب', [r['branch'] for r in summary_rows[:8]], [r['amount'] for r in summary_rows[:8]], Qt.GlobalColor.darkGreen)
        self._fill_simple_table(self.tbl_adv_summary, [
            [r['branch'], _fmt_money(r['amount']), r['count'], r['top_name'], _fmt_money(r['top_amount']), _fmt_pct(r['top_amount'], r['amount']), r['pct']]
            for r in summary_rows
        ])
        top3 = current[:3]
        self._render_single_series_chart(self.adv_chart_top3, 'أفضل 3 موظفين', [r['name'] for r in top3], [r['amount'] for r in top3], Qt.GlobalColor.darkBlue)
        self._fill_simple_table(self.tbl_adv_top3, [
            [i+1, r['name'], r['branch'], _fmt_money(r['amount']), _fmt_money(r['net']), _fmt_money(r['apps']), _fmt_pct(r['amount'], total_current)]
            for i, r in enumerate(top3)
        ])
        self._render_single_series_chart(self.adv_chart_all, 'كل الموظفين من الأعلى إلى الأقل', [r['name'] for r in current[:12]], [r['amount'] for r in current[:12]], Qt.GlobalColor.darkMagenta)
        self._fill_simple_table(self.tbl_adv_all, [
            [i+1, r['code'], r['name'], r['branch'], _fmt_money(r['amount']), _fmt_money(r['net']), _fmt_money(r['apps']), _fmt_pct(r['amount'], total_current)]
            for i, r in enumerate(current)
        ])
        prev = self._employee_payroll_for_months(self._selected_or_range_months("a", month_a, month_a_to), branch, category, job=job)
        prev_map = {r['code']: r for r in prev}
        curr_map = {r['code']: r for r in current}
        codes = set(prev_map) | set(curr_map)
        emp_cmp = []
        for code in codes:
            a = prev_map.get(code, {'name':'','branch':'غير محدد','amount':0.0})
            b = curr_map.get(code, {'name':'','branch':'غير محدد','amount':0.0})
            delta = float(b['amount']) - float(a['amount'])
            emp_cmp.append({
                'name': b.get('name') or a.get('name') or '',
                'branch': b.get('branch') or a.get('branch') or 'غير محدد',
                'a': float(a['amount']), 'b': float(b['amount']), 'delta': delta, 'pct': _fmt_pct(delta, a.get('amount',0.0) or 0.0)
            })
        emp_cmp.sort(key=lambda x: abs(x['delta']), reverse=True)
        prev_summary, total_prev = self._branch_summary_from_employees(prev)
        prev_branch_map = {r['branch']: r for r in prev_summary}
        curr_branch_map = {r['branch']: r for r in summary_rows}
        branches = sorted(set(prev_branch_map) | set(curr_branch_map))
        branch_cmp_rows = []
        for br in branches:
            a = float(prev_branch_map.get(br, {}).get('amount', 0.0))
            b = float(curr_branch_map.get(br, {}).get('amount', 0.0))
            c = int(curr_branch_map.get(br, {}).get('count', 0) or prev_branch_map.get(br, {}).get('count', 0))
            branch_cmp_rows.append([br, _fmt_money(a), _fmt_money(b), _fmt_money(b-a), _fmt_pct(b-a, a), c])
        self._set_kpi(self.cmp_total_a, _fmt_money(total_prev))
        self._set_kpi(self.cmp_total_b, _fmt_money(total_current))
        self._set_kpi(self.cmp_delta, _fmt_money(total_current-total_prev))
        self._set_kpi(self.cmp_pct, _fmt_pct(total_current-total_prev, total_prev))
        top_br_cmp = branch_cmp_rows[:8]
        self._render_double_series_chart(self.adv_chart_cmp_branches, 'مقارنة الفروع بين الفترتين', [r[0] for r in top_br_cmp], [float(str(r[1]).replace(',','')) for r in top_br_cmp], [float(str(r[2]).replace(',','')) for r in top_br_cmp], label_a, label_b)
        top_emp_cmp = emp_cmp[:8]
        self._render_double_series_chart(self.adv_chart_cmp_emps, 'مقارنة الموظفين بين الفترتين', [r['name'] for r in top_emp_cmp], [r['a'] for r in top_emp_cmp], [r['b'] for r in top_emp_cmp], label_a, label_b)
        self._fill_simple_table(self.tbl_adv_cmp_branches, top_br_cmp)
        self._fill_simple_table(self.tbl_adv_cmp_emps, [
            [i+1, r['name'], r['branch'], _fmt_money(r['a']), _fmt_money(r['b']), _fmt_money(r['delta']), r['pct']]
            for i, r in enumerate(emp_cmp[:20])
        ])
        self._refresh_apps_analytics(month_a, month_a_to, month_b, month_b_to, branch, category)
        self._refresh_roles_analytics(month_a, month_a_to, month_b, month_b_to, branch, category)
        self._refresh_insights_analytics(month_a, month_a_to, month_b, month_b_to, branch, category)
    def _employee_reason_text(self, prev_row: Optional[dict], curr_row: Optional[dict]) -> str:
        try:
            a = prev_row or {}
            b = curr_row or {}
            parts = []
            app_delta = float(b.get('apps', 0.0) or 0.0) - float(a.get('apps', 0.0) or 0.0)
            if abs(app_delta) > 0.01:
                parts.append(("زيادة تطبيقات" if app_delta > 0 else "انخفاض تطبيقات") + f" {_fmt_money(abs(app_delta))}")
            net_delta = float(b.get('net', 0.0) or 0.0) - float(a.get('net', 0.0) or 0.0)
            if abs(net_delta) > 0.01:
                parts.append(("زيادة صافي" if net_delta > 0 else "انخفاض صافي") + f" {_fmt_money(abs(net_delta))}")
            daily_delta = float(b.get('adv_daily', 0.0) or 0.0) - float(a.get('adv_daily', 0.0) or 0.0)
            if abs(daily_delta) > 0.01:
                parts.append(("زيادة سلف يومية" if daily_delta > 0 else "انخفاض سلف يومية") + f" {_fmt_money(abs(daily_delta))}")
            day20_delta = float(b.get('adv_day20', 0.0) or 0.0) - float(a.get('adv_day20', 0.0) or 0.0)
            if abs(day20_delta) > 0.01:
                parts.append(("زيادة سلف يوم 20" if day20_delta > 0 else "انخفاض سلف يوم 20") + f" {_fmt_money(abs(day20_delta))}")
            adv_delta = float(b.get('advances', 0.0) or 0.0) - float(a.get('advances', 0.0) or 0.0)
            if abs(adv_delta) > 0.01 and abs(daily_delta) <= 0.01 and abs(day20_delta) <= 0.01:
                parts.append(("زيادة سلف" if adv_delta > 0 else "انخفاض سلف") + f" {_fmt_money(abs(adv_delta))}")
            ins_delta = float(b.get('insurance', 0.0) or 0.0) - float(a.get('insurance', 0.0) or 0.0)
            if abs(ins_delta) > 0.01:
                parts.append(("زيادة خصم تأمين" if ins_delta > 0 else "انخفاض خصم تأمين") + f" {_fmt_money(abs(ins_delta))}")
            fel_delta = float(b.get('fellowship', 0.0) or 0.0) - float(a.get('fellowship', 0.0) or 0.0)
            if abs(fel_delta) > 0.01:
                parts.append(("زيادة زمالة/خصم" if fel_delta > 0 else "انخفاض زمالة/خصم") + f" {_fmt_money(abs(fel_delta))}")
            dd_delta = float(b.get('deduction_days', 0.0) or 0.0) - float(a.get('deduction_days', 0.0) or 0.0)
            if abs(dd_delta) > 0.01:
                parts.append(("زيادة أيام خصم" if dd_delta > 0 else "انخفاض أيام خصم") + f" {dd_delta:.1f}")
            if not parts:
                diff = float(b.get('amount',0.0) or 0.0) - float(a.get('amount',0.0) or 0.0)
                parts.append("زيادة غير مصنفة" if diff > 0.01 else ("نقص غير مصنف" if diff < -0.01 else "ثبات تقريبي"))
            return " + ".join(parts)
        except Exception:
            return "-"
    def _difference_severity(self, delta: float, base: float) -> str:
        try:
            pct = abs(float(delta or 0.0)) / (abs(float(base or 0.0)) or 1.0)
            if pct >= 0.5:
                return "عالية"
            if pct >= 0.2:
                return "متوسطة"
            return "منخفضة"
        except Exception:
            return "-"
    def _fill_insights_table(self, rows: List[list]):
        self.tbl_adv_insights.setRowCount(0)
        for rowvals in rows:
            r = self.tbl_adv_insights.rowCount(); self.tbl_adv_insights.insertRow(r)
            try:
                delta_num = float(rowvals[5])
            except Exception:
                delta_num = 0.0
            bg = QColor('#ecfdf5') if delta_num > 0 else (QColor('#fef2f2') if delta_num < 0 else QColor('#f8fafc'))
            for c, val in enumerate(rowvals):
                it = QTableWidgetItem(str(val))
                it.setTextAlignment(Qt.AlignCenter)
                if c in (1,2,8):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setBackground(bg)
                self.tbl_adv_insights.setItem(r, c, it)
    def _refresh_insights_analytics(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: str, category: Optional[str]):
        job = self._selected_adv_job()
        prev = self._employee_payroll_for_months(self._selected_or_range_months('a', month_a, month_a_to), branch, category, job=job)
        curr = self._employee_payroll_for_months(self._selected_or_range_months('b', month_b, month_b_to), branch, category, job=job)
        prev_map = {r['code'] or r['name']: r for r in prev}
        curr_map = {r['code'] or r['name']: r for r in curr}
        keys = set(prev_map) | set(curr_map)
        rows = []
        branch_delta = defaultdict(float)
        job_delta = defaultdict(float)
        with self.session_factory() as s:
            job_map = {str(code or ''): str(jobt or 'غير محدد') for code, jobt in s.execute(select(Employee.code, Employee.job_title)).all()}
        for k in keys:
            a = prev_map.get(k, {})
            b = curr_map.get(k, {})
            name = b.get('name') or a.get('name') or ''
            br = b.get('branch') or a.get('branch') or 'غير محدد'
            basic = float(b.get('basic', 0.0) or 0.0)
            actual = float(b.get('amount', 0.0) or 0.0)
            single_mode = self.cmb_mode.currentText().strip() in ('شهر واحد', 'عدة شهور', 'تحليل سنة كاملة', 'تحليل سنة')
            if single_mode:
                delta = actual - basic
                pct = _fmt_pct(delta, basic or 0.0)
                sev = self._difference_severity(delta, basic or actual or 1.0)
                reason = self._employee_reason_text({'amount': basic, 'net': 0.0, 'apps': 0.0, 'advances': 0.0, 'insurance': 0.0, 'fellowship': 0.0, 'deduction_days': 0.0}, b)
            else:
                delta = actual - float(a.get('amount', 0.0) or 0.0)
                pct = _fmt_pct(delta, a.get('amount', 0.0) or 0.0)
                sev = self._difference_severity(delta, a.get('amount',0.0) or actual or 1.0)
                reason = self._employee_reason_text(a, b)
            rows.append(['موظف', name, br, _fmt_money(basic), _fmt_money(actual), delta, pct, sev, reason])
            branch_delta[br] += delta
            job_name = b.get('job') or a.get('job') or job_map.get(str(b.get('code') or a.get('code') or ''), 'غير محدد')
            job_delta[str(job_name or 'غير محدد')] += delta
        rows.sort(key=lambda x: abs(float(x[5] or 0.0)), reverse=True)
        top_increase = max(rows, key=lambda x: float(x[5]), default=None)
        top_decrease = min(rows, key=lambda x: float(x[5]), default=None)
        top_branch = max(branch_delta.items(), key=lambda x: abs(x[1]), default=("-", 0.0))
        top_job = max(job_delta.items(), key=lambda x: abs(x[1]), default=("-", 0.0))
        self._set_kpi(self.ins_kpi_up, f"{top_increase[1]} — {_fmt_money(top_increase[5])}" if top_increase else '-')
        self._set_kpi(self.ins_kpi_down, f"{top_decrease[1]} — {_fmt_money(top_decrease[5])}" if top_decrease else '-')
        self._set_kpi(self.ins_kpi_branch, f"{top_branch[0]} — {_fmt_money(top_branch[1])}")
        self._set_kpi(self.ins_kpi_job, f"{top_job[0]} — {_fmt_money(top_job[1])}")
        top_chart = rows[:8]
        self._render_single_series_chart(self.ins_chart, 'أهم فروقات المرتبات', [r[1] for r in top_chart], [abs(float(r[5] or 0.0)) for r in top_chart], Qt.GlobalColor.darkRed)
        self._fill_insights_table(rows[:40])
    def _export_advanced_excel(self, path: str):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Dashboard'
        ws.append(['العنوان','القيمة'])
        ws.append(['إجمالي الرواتب', self.kpi_total._value.text()])
        ws.append(['عدد الموظفين', self.kpi_count._value.text()])
        ws.append(['أعلى موظف', self.kpi_top._value.text()])
        ws.append(['متوسط الموظف', self.kpi_avg._value.text()])
        ws.append(['الوظيفة', getattr(self, 'cmb_adv_job', QComboBox()).currentText() if hasattr(self, 'cmb_adv_job') else 'الكل'])
        def _style_sheet(sh):
            for c in sh[1]:
                c.font = Font(bold=True)
                c.fill = PatternFill('solid', fgColor='D9EAF7')
                c.alignment = Alignment(horizontal='center', vertical='center')
            sh.freeze_panes = 'A2'
            for row in sh.iter_rows():
                for cell in row:
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            for col in sh.columns:
                letter = col[0].column_letter
                max_len = max(len(str(cell.value or '')) for cell in col) if col else 10
                sh.column_dimensions[letter].width = min(55, max(12, max_len + 2))
        def dump_table(title, tbl):
            sh = wb.create_sheet(title)
            headers = [tbl.horizontalHeaderItem(c).text() if tbl.horizontalHeaderItem(c) else f'Col {c+1}' for c in range(tbl.columnCount())]
            sh.append(headers)
            for r in range(tbl.rowCount()):
                sh.append([(tbl.item(r,c).text() if tbl.item(r,c) else '') for c in range(tbl.columnCount())])
            _style_sheet(sh)
        _style_sheet(ws)
        dump_table('CurrentItems', self.tbl_metrics)
        dump_table('CurrentBranches', self.tbl_branches)
        dump_table('CurrentEmployees', self.tbl_employees)
        dump_table('AdvSummary', self.tbl_adv_summary)
        dump_table('Top3', self.tbl_adv_top3)
        dump_table('AllEmployees', self.tbl_adv_all)
        dump_table('CompareBranches', self.tbl_adv_cmp_branches)
        dump_table('CompareEmployees', self.tbl_adv_cmp_emps)
        if hasattr(self, 'tbl_adv_apps_summary'):
            dump_table('AppsSummary', self.tbl_adv_apps_summary)
            dump_table('AppsAllEmployees', self.tbl_adv_apps_all)
            dump_table('AppsCompareBranches', self.tbl_adv_apps_cmp_branches)
            dump_table('AppsCompareEmployees', self.tbl_adv_apps_cmp_emps)
        if hasattr(self, 'tbl_adv_roles'):
            dump_table('RolesSummary', self.tbl_adv_roles)
            dump_table('RolesCompare', self.tbl_adv_roles_cmp)
        if hasattr(self, 'tbl_adv_insights'):
            dump_table('Insights', self.tbl_adv_insights)
        wb.save(path)
        self._msg('تم', 'تم حفظ ملف Excel بنجاح.')
    # ---------------- Exportable dialog (PDF/PNG) ----------------
    def _show_exportable_dialog(self, title: str, header: str, body: str):
        """Show a nice dialog that can be exported to PDF/PNG.
        UI-only. Does not modify any data.
        """
        from PySide6.QtWidgets import (
            QDialog,
            QVBoxLayout,
            QHBoxLayout,
            QPushButton,
            QTextEdit,
            QLabel,
            QFileDialog,
        )
        from PySide6.QtGui import QPixmap, QPainter
        from PySide6.QtCore import Qt, QRect
        dlg = QDialog(self)
        # _LIGHT_EXPORT_DIALOG: force light look (avoid black dialogs from any global dark palettes)
        dlg.setStyleSheet("""
            QDialog { background: #ffffff; color: #111111; }
            QLabel { color: #111111; font-size: 12px; }
            QPlainTextEdit, QTextEdit { background: #ffffff; color: #111111; border: 1px solid #cfd8dc; border-radius: 6px; padding: 8px; font-family: 'Segoe UI'; font-size: 11px; }
            QPushButton { background: #00A8A8; color: white; border: none; border-radius: 8px; padding: 8px 14px; min-width: 120px; }
            QPushButton:hover { background: #08b8b8; }
            QPushButton:pressed { background: #009595; }
        """)
        dlg.setWindowTitle(title)
        # اجبار الحوار يكون فاتح (بدون خلفية سودة بسبب الثيم العام)
        dlg.setStyleSheet("""
            QDialog { background: #FFFFFF; }
            QLabel { color: #111111; font-size: 12px; }
            QTextEdit { background: #FFFFFF; color: #111111; border: 1px solid #C9D3E1; border-radius: 8px; }
            QPushButton { padding: 6px 14px; border-radius: 8px; }
        """)
        dlg.setModal(True)
        dlg.resize(560, 520)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(10)
        lbl_h = QLabel(header)
        lbl_h.setWordWrap(True)
        lbl_h.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_h.setStyleSheet("font-weight:800; font-size:12px;")
        v.addWidget(lbl_h)
        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(body)
        txt.setStyleSheet("font-size:11px;")
        v.addWidget(txt, 1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_png = QPushButton("تصدير PNG")
        btn_pdf = QPushButton("تصدير PDF")
        btn_close = QPushButton("إغلاق")
        btn_close.setDefault(True)
        btns.addWidget(btn_png)
        btns.addWidget(btn_pdf)
        btns.addWidget(btn_close)
        v.addLayout(btns)
        def _render_to_pixmap() -> 'QPixmap':
            """لقطة شاشة للحوار بشكل آمن (بدون QPainter على QPixmap لتفادي الكراش/الـ blank)."""
            # لازم يكون اتعمل له show قبل grab عشان ياخد كل الـ children
            pm = dlg.grab()
            if pm.isNull():
                # fallback آمن
                from PySide6.QtGui import QPixmap
                pm = QPixmap(dlg.size())
                pm.fill(Qt.white)
            return pm
        def _save_png():
            """تصدير الشاشة كصورة PNG بشكل آمن."""
            path, _ = QFileDialog.getSaveFileName(dlg, "حفظ صورة", "reasons.png", "PNG Files (*.png)")
            if not path:
                return
            pm = _render_to_pixmap()
            if pm.isNull():
                QMessageBox.warning(dlg, "خطأ", "لم يتم التقاط صورة من الشاشة.")
                return
            pm.save(path, "PNG")
        def _save_pdf():
            """تصدير شاشة (سبب الزيادة) إلى PDF بشكل ثابت بدون blank أو كراش."""
            from PySide6.QtGui import QPdfWriter, QPageSize
            path, _ = QFileDialog.getSaveFileName(dlg, "حفظ PDF", "reasons.pdf", "PDF Files (*.pdf)")
            if not path:
                return
            pm = _render_to_pixmap()
            if pm.isNull():
                QMessageBox.warning(dlg, "خطأ", "لم يتم التقاط صورة من الشاشة.")
                return
            writer = QPdfWriter(path)
            writer.setPageSize(QPageSize(QPageSize.A4))
            writer.setResolution(144)
            painter = QPainter(writer)
            try:
                painter.setRenderHint(QPainter.Antialiasing)
                page_rect = writer.pageLayout().paintRectPixels(writer.resolution())
                scaled = pm.scaled(page_rect.width(), page_rect.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                x = int((page_rect.width() - scaled.width()) / 2)
                y = int((page_rect.height() - scaled.height()) / 2)
                painter.drawPixmap(x, y, scaled)
            finally:
                painter.end()
        btn_png.clicked.connect(_save_png)
        btn_pdf.clicked.connect(_save_pdf)
        btn_close.clicked.connect(dlg.accept)
        dlg.exec()
# ---------------- Export ----------------
    # ---------------- Drill-down ----------------
    def _on_branch_double_click(self, row: int, col: int):
        try:
            branch = self.tbl_branches.item(row, 0).text().strip()
        except Exception:
            return
        if self.cmb_mode.currentText().strip() != "مقارنة شهرين":
            return
        month_a = self.cmb_month_a.currentText().strip()
        month_a_to = self.cmb_month_a_to.currentText().strip()
        month_b = self.cmb_month_b.currentText().strip()
        month_b_to = self.cmb_month_b_to.currentText().strip()
        label_a = self._selection_label("a", month_a, month_a_to)
        label_b = self._selection_label("b", month_b, month_b_to)
        category = self._category_key()
        self._fill_employees_table(month_a, month_a_to, month_b, month_b_to, branch=branch, category=category)
    def _employee_deltas(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: Optional[str], category: Optional[str], top_n: int = 10):
        with self.session_factory() as s:
            def _per_emp_range(start_month: str, end_month: str):
                q = (
                    select(
                        Employee.code,
                        Employee.name,
                        Employee.branch,
                        func.sum(PayrollLine.net_salary),
                        func.sum(PayrollLine.app_amount),
                        func.sum(PayrollLine.commission),
                        func.sum(PayrollLine.insurance_deduction),
                        func.sum(PayrollLine.fellowship),
                    )
                    .join(PayrollLine, PayrollLine.employee_id == Employee.id)
                    .join(PayrollRun, PayrollRun.id == PayrollLine.payroll_run_id)
                    .where(PayrollRun.month.in_(self._months_between(start_month, end_month)))
                    .group_by(Employee.code, Employee.name, Employee.branch)
                )
                if branch:
                    q = q.where(Employee.branch == branch)
                if category:
                    if category == "normal":
                        q = q.where(or_(PayrollLine.category.is_(None), PayrollLine.category == "", PayrollLine.category == "normal"))
                        q = q.where(or_(PayrollRun.category.is_(None), PayrollRun.category == "", PayrollRun.category == "normal"))
                    else:
                        q = q.where(PayrollLine.category == category)
                        q = q.where(PayrollRun.category == category)
                out = {}
                for code, name, branch_name, net, apps, comm, ins, fell in s.execute(q).all():
                    if not self._branch_allowed(branch_name):
                        continue
                    out[str(code)] = {
                        "name": str(name),
                        "branch": str(branch_name or "غير محدد"),
                        "net": float(net or 0.0),
                        "apps": float(apps or 0.0),
                        "comm": float(comm or 0.0),
                        "ins": float(ins or 0.0),
                        "fell": float(fell or 0.0),
                    }
                return out
            a = _per_emp_range(month_a, month_a_to)
            b = _per_emp_range(month_b, month_b_to)
        codes = set(a.keys()) | set(b.keys())
        rows = []
        for code in codes:
            ra = a.get(code, {"name":"", "net":0,"apps":0,"comm":0,"ins":0,"fell":0})
            rb = b.get(code, {"name":"", "net":0,"apps":0,"comm":0,"ins":0,"fell":0})
            name = rb.get("name") or ra.get("name") or ""
            cost_a = ra["net"] + ra["apps"]
            cost_b = rb["net"] + rb["apps"]
            d_cost = cost_b - cost_a
            drivers = {
                "صافي": (rb["net"] - ra["net"]),
                "تطبيقات": (rb["apps"] - ra["apps"]),
                "عمولة": (rb["comm"] - ra["comm"]),
                "تأمينات": (rb["ins"] - ra["ins"]),
                "زمالة": (rb["fell"] - ra["fell"]),
            }
            biggest = max(drivers.items(), key=lambda kv: abs(kv[1]))[0] if drivers else "-"
            rows.append((code, name, d_cost, biggest))
        rows.sort(key=lambda x: abs(x[2]), reverse=True)
        return rows[:top_n]
    def _fill_employees_table(self, month_a: str, month_a_to: str, month_b: str, month_b_to: str, branch: str, category: Optional[str]):
        self.tbl_employees.setRowCount(0)
        label_a = self._selection_label("a", month_a, month_a_to)
        label_b = self._selection_label("b", month_b, month_b_to)
        emps = self._employee_deltas(month_a, month_a_to, month_b, month_b_to, branch=branch, category=category, top_n=10)
        for code, name, d_cost, biggest in emps:
            r = self.tbl_employees.rowCount()
            self.tbl_employees.insertRow(r)
            self.tbl_employees.setItem(r, 0, QTableWidgetItem(str(code)))
            self.tbl_employees.setItem(r, 1, QTableWidgetItem(str(name)))
            self.tbl_employees.setItem(r, 2, QTableWidgetItem(label_a))
            self.tbl_employees.setItem(r, 3, QTableWidgetItem(label_b))
            it_delta = QTableWidgetItem(_fmt_money(d_cost))
            it_delta.setData(Qt.UserRole, float(d_cost))
            it_delta.setTextAlignment(Qt.AlignCenter)
            self.tbl_employees.setItem(r, 4, it_delta)
            self.tbl_employees.setItem(r, 5, QTableWidgetItem(str(biggest)))
    def _export_excel(self):
        if hasattr(self, "main_tabs") and self.main_tabs.currentIndex() == 1:
            path, _ = QFileDialog.getSaveFileName(self, "حفظ Excel", "payroll_analytics_advanced.xlsx", "Excel (*.xlsx)")
            if not path:
                return
            return self._export_advanced_excel(path)
        subtitle_lines = [
            f"الوضع: {self.cmb_mode.currentText().strip()}",
            f"الفئة: {self.cmb_category.currentText().strip()}",
            f"الفرع: {self.cmb_branch.currentText().strip()}",
            self.lbl_summary.text().strip(),
        ]
        return unified_export_tables_bundle_to_excel(
            self,
            [self.tbl_metrics, self.tbl_branches, self.tbl_employees],
            default_filename='payroll_analytics.xlsx',
            sheet_names=['Items', 'Branches', 'Employees'],
            title='تحليل المرتبات',
            subtitle_lines=[x for x in subtitle_lines if x],
        )
    def export_report(self, kind: str):
        kind = (kind or '').lower().strip()
        if kind in ('excel', 'xlsx', 'xls'):
            return self._export_excel()
        mode = self.cmb_mode.currentText().strip()
        if mode == "تحليل سنة كاملة":
            year = self.cmb_year.currentText().strip() or "YEAR"
            ext = 'png' if kind == 'png' else 'pdf'
            default_name = f"Payroll_Analytics_{year}.{ext}"
        else:
            month_a, month_a_to, month_b, month_b_to = self._resolve_mode_periods()
            ext = 'png' if kind == 'png' else 'pdf'
            if month_a == month_b and month_a_to == month_b_to:
                if month_a == month_a_to:
                    default_name = f"Payroll_Analytics_{month_a}.{ext}"
                else:
                    default_name = f"Payroll_Analytics_{month_a}_to_{month_a_to}.{ext}"
            else:
                default_name = f"Payroll_Analytics_{month_a}_vs_{month_b}.{ext}"
        if kind == 'png':
            return unified_export_widget_to_image(self, self, default_filename=default_name)
        subtitle_lines = [
            f"الوضع: {self.cmb_mode.currentText().strip()}",
            f"الفئة: {self.cmb_category.currentText().strip()}",
            f"الفرع: {self.cmb_branch.currentText().strip()}",
            self.lbl_summary.text().strip(),
        ]
        return unified_export_widget_to_pdf(
            self,
            self,
            default_filename=default_name,
            title='تحليل المرتبات',
            subtitle_lines=[x for x in subtitle_lines if x],
            prefer_table=True,
        )
    def _clone_table_for_viewer(self, src: QTableWidget) -> QTableWidget:
        table = QTableWidget(src.rowCount(), src.columnCount())
        headers = []
        for c in range(src.columnCount()):
            item = src.horizontalHeaderItem(c)
            headers.append(item.text() if item else f"{c+1}")
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setStretchLastSection(True)
        try:
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        except Exception:
            pass
        table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        table.setMinimumHeight(max(260, min(760, 42 + src.rowCount() * 30)))
        for r in range(src.rowCount()):
            for c in range(src.columnCount()):
                it = src.item(r, c)
                clone = QTableWidgetItem(it.text() if it else "")
                if it is not None:
                    clone.setTextAlignment(it.textAlignment())
                    clone.setFont(it.font())
                    if it.background().style() != Qt.NoBrush:
                        clone.setBackground(it.background())
                    if it.foreground().style() != Qt.NoBrush:
                        clone.setForeground(it.foreground())
                table.setItem(r, c, clone)
        for c in range(src.columnCount()):
            try:
                mode = src.horizontalHeader().sectionResizeMode(c)
                table.horizontalHeader().setSectionResizeMode(c, mode)
            except Exception:
                table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        return table
    def _clone_chart_for_viewer(self, src: QChartView) -> QWidget:
        box = QFrame()
        box.setFrameShape(QFrame.StyledPanel)
        box.setStyleSheet("QFrame{background:#ffffff;border:1px solid #dbe7f3;border-radius:12px;}")
        box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        title = ""
        try:
            title = src.chart().title() or "رسم بياني"
        except Exception:
            title = "رسم بياني"
        lbl_title = QLabel(title)
        lbl_title.setFont(self._title_font)
        lbl_title.setStyleSheet("color:#0f172a;background:transparent;")
        lay.addWidget(lbl_title)
        img = QLabel()
        img.setAlignment(Qt.AlignCenter)
        img.setStyleSheet("background:#ffffff;")
        img.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        img.setMinimumHeight(680)
        pm = src.grab()
        if pm.isNull():
            pm = QPixmap(max(src.width(), 1200), max(src.height(), 420))
            pm.fill(Qt.white)
            painter = QPainter(pm)
            src.render(painter)
            painter.end()
        scaled = pm.scaled(1900, 820, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img.setPixmap(scaled)
        lay.addWidget(img, 1)
        return box
    def _append_widget_clone(self, dst_layout: QVBoxLayout, widget: QWidget):
        try:
            if not widget.isVisible():
                return
            if widget.width() <= 4 and widget.height() <= 4:
                return
        except Exception:
            pass
        if isinstance(widget, QTableWidget):
            dst_layout.addWidget(self._clone_table_for_viewer(widget))
            return
        if isinstance(widget, QChartView):
            dst_layout.addWidget(self._clone_chart_for_viewer(widget))
            return
        if isinstance(widget, QLabel):
            text = (widget.text() or "").strip()
            if text:
                lbl = QLabel(text)
                lbl.setWordWrap(True)
                lbl.setAlignment(widget.alignment())
                lbl.setStyleSheet("color:#0f172a; background:transparent; padding:2px 4px;")
                lbl.setFont(widget.font())
                dst_layout.addWidget(lbl)
            return
        if isinstance(widget, QGroupBox):
            grp = QGroupBox(widget.title())
            grp.setStyleSheet(widget.styleSheet())
            lay = QVBoxLayout(grp)
            lay.setContentsMargins(8, 8, 8, 8)
            if widget.layout() is not None:
                self._copy_layout_content(widget.layout(), lay)
            dst_layout.addWidget(grp)
            return
        if isinstance(widget, (QFrame, QWidget)) and widget.layout() is not None:
            box = QFrame()
            box.setStyleSheet("QFrame{background:#ffffff;border:none;}")
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            self._copy_layout_content(widget.layout(), lay)
            if lay.count() > 0:
                dst_layout.addWidget(box)
            return
    def _copy_layout_content(self, src_layout, dst_layout: QVBoxLayout):
        for i in range(src_layout.count()):
            item = src_layout.itemAt(i)
            if item is None:
                continue
            if item.widget() is not None:
                self._append_widget_clone(dst_layout, item.widget())
            elif item.layout() is not None:
                self._copy_layout_content(item.layout(), dst_layout)
    def _open_fullscreen_viewer(self, mode: str = "current"):
        dlg = QDialog(self)
        dlg.setWindowTitle("عرض التحليل كاملًا")
        dlg.resize(1700, 980)
        dlg.setModal(True)
        dlg.setStyleSheet("QDialog{background:#f8fbff;} QScrollArea{background:#f8fbff;border:1px solid #dbe7f3;border-radius:12px;} QWidget{background:#f8fbff;} QPushButton{background:#ffffff;color:#0f172a;border:1px solid #c9d8e6;border-radius:10px;padding:8px 16px;} QPushButton:hover{background:#eef6ff;}")
        main = QVBoxLayout(dlg)
        main.setContentsMargins(10, 10, 10, 10)
        header = QLabel(self.lbl_summary.text().strip() or ("التحليل الحالي" if mode == "current" else "التحليل المطور"))
        header.setFont(self._title_font)
        header.setStyleSheet("color:#0f172a;padding:4px 6px;")
        main.addWidget(header)
        toolbar = QHBoxLayout()
        toolbar.addStretch(1)
        btn_excel = QPushButton("تصدير Excel")
        btn_pdf = QPushButton("تصدير PDF")
        btn_close = QPushButton("إغلاق")
        toolbar.addWidget(btn_excel)
        toolbar.addWidget(btn_pdf)
        toolbar.addWidget(btn_close)
        main.addLayout(toolbar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        host = QWidget()
        host_l = QVBoxLayout(host)
        host_l.setContentsMargins(10, 10, 10, 10)
        host_l.setSpacing(14)
        source = self.current_page if mode == "current" else self.adv_tabs.currentWidget()
        if source is not None and source.layout() is not None:
            self._copy_layout_content(source.layout(), host_l)
        else:
            host_l.addWidget(QLabel("لا توجد بيانات جاهزة للعرض الكامل."))
        scroll.setWidget(host)
        main.addWidget(scroll, 1)
        def _export_full_excel():
            try:
                title = "التحليل الحالي الكامل" if mode == "current" else f"التحليل المطور الكامل - {self.adv_tabs.tabText(self.adv_tabs.currentIndex()).strip()}"
                subtitle_lines = [
                    f"الوضع: {self.cmb_mode.currentText().strip()}",
                    f"الفئة: {self.cmb_category.currentText().strip()}",
                    f"الفرع: {self.cmb_branch.currentText().strip()}",
                    self.lbl_summary.text().strip(),
                ]
                tables = [t for t in host.findChildren(QTableWidget) if t.columnCount() > 0]
                if not tables:
                    self._msg("تنبيه", "لا توجد جداول جاهزة للتصدير في هذا العرض.")
                    return
                sheet_names = []
                for idx, t in enumerate(tables, start=1):
                    name = f"Table_{idx}"
                    parent = t.parentWidget()
                    for _ in range(4):
                        if parent is None:
                            break
                        if isinstance(parent, QGroupBox) and parent.title().strip():
                            name = parent.title().strip()[:31]
                            break
                        parent = parent.parentWidget()
                    sheet_names.append(name[:31])
                unified_export_tables_bundle_to_excel(
                    dlg,
                    tables,
                    default_filename=("current_fullscreen.xlsx" if mode == "current" else "advanced_fullscreen.xlsx"),
                    sheet_names=sheet_names,
                    title=title,
                    subtitle_lines=[x for x in subtitle_lines if x],
                )
            except Exception as e:
                self._msg("خطأ", f"تعذر تصدير Excel\n{e}")
        def _export_full_pdf():
            try:
                title = "التحليل الحالي الكامل" if mode == "current" else f"التحليل المطور الكامل - {self.adv_tabs.tabText(self.adv_tabs.currentIndex()).strip()}"
                subtitle_lines = [
                    f"الوضع: {self.cmb_mode.currentText().strip()}",
                    f"الفئة: {self.cmb_category.currentText().strip()}",
                    f"الفرع: {self.cmb_branch.currentText().strip()}",
                    self.lbl_summary.text().strip(),
                ]
                unified_export_widget_to_pdf(
                    dlg,
                    host,
                    default_filename=("current_fullscreen.pdf" if mode == "current" else "advanced_fullscreen.pdf"),
                    title=title,
                    subtitle_lines=[x for x in subtitle_lines if x],
                    prefer_table=True,
                )
            except Exception as e:
                self._msg("خطأ", f"تعذر تصدير PDF\n{e}")
        btn_excel.clicked.connect(_export_full_excel)
        btn_pdf.clicked.connect(_export_full_pdf)
        btn_close.clicked.connect(dlg.accept)
        dlg.exec()
    # ---------------- Utils ----------------
    def _set_busy(self, busy: bool):
        try:
            self.btn_analyze.setEnabled(not busy)
            self.btn_reason.setEnabled(not busy)
            self.btn_export_png.setEnabled(not busy)
            self.btn_export_pdf.setEnabled(not busy)
            self.btn_export_excel.setEnabled(not busy)
        except Exception:
            pass
        if hasattr(self, 'lbl_status'):
            self.lbl_status.setText('جاري التحليل...' if busy else '')
        try:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()
        except Exception:
            pass
    def _msg(self, title: str, text: str):
        try:
            box = QMessageBox(self)
            box.setWindowTitle(title)
            box.setText(text)
            box.setIcon(QMessageBox.Information)
            # force light dialog
            box.setStyleSheet(
                "QMessageBox, QWidget{background:#ffffff;color:#111;} QLabel{color:#111;} QPushButton{min-width:90px;padding:6px 10px;}"
            )
            box.exec()
        except Exception:
            pass
    def _selected_single_branch(self) -> Optional[str]:
        try:
            t = self.cmb_branch.currentText().strip()
            return None if not t or t == "الكل" else t
        except Exception:
            return None
    def _open_payroll_trend(self):
        try:
            dlg = PayrollTrendDialog(
                session_factory=self.session_factory,
                anchor_month=self.cmb_month_a.currentText().strip() or self.cmb_month_a.itemText(0),
                all_branches=self._all_branch_names(),
                selected_branch=self._selected_single_branch(),
                included_branches=list(self._included_branches),
                excluded_branches=list(self._excluded_branches),
                category=self._category_key(),
                parent=self,
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.warning(self, "خطأ", f"تعذر فتح تحليل الاتجاه.\n{e}")
# --- Payroll Trend Pro Added ---
class PayrollTrendDialog(QDialog):
    def __init__(self, session_factory, anchor_month: str, all_branches=None, selected_branch: Optional[str]=None,
                 included_branches=None, excluded_branches=None, category: Optional[str]=None, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.anchor_month = anchor_month
        self.all_branches = list(all_branches or [])
        self.selected_branch = selected_branch
        self.included_branches = list(included_branches or [])
        self.excluded_branches = list(excluded_branches or [])
        self.category = category
        self.chart_views = []
        self._current_rows = []
        self._rows_cache: Dict[Tuple[str, int, str, str, str], List[Tuple[str, float]]] = {}
        self._month_detail_cache: Dict[Tuple[str, str, str, str], dict] = {}
        self._anomaly_cache: Dict[Tuple[Tuple[str, float], ...], dict] = {}
        self._maximized = False
        self.setWindowTitle("تحليل اتجاه المرتبات")
        self.resize(1120, 720)
        self._build()
        self._load_defaults()
        self.refresh()
    def _build(self):
        self.setStyleSheet("""
            QDialog {
                background: #eef4fb;
                color: #0f172a;
            }
            QLabel {
                color: #0f172a;
                background: transparent;
            }
            QTabWidget::pane {
                border: 1px solid #dbe7f3;
                background: #ffffff;
                border-radius: 12px;
            }
            QTabBar::tab {
                background: #edf4ff;
                color: #1e3a8a;
                border: 1px solid #cfe0f5;
                border-bottom: none;
                padding: 8px 14px;
                min-width: 120px;
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                font-weight: 700;
            }
            QTabBar::tab:selected {
                background: #ffffff;
                color: #0f172a;
            }
            QTableWidget {
                background: #ffffff;
                alternate-background-color: #f8fbff;
                gridline-color: #e2e8f0;
                color: #0f172a;
                selection-background-color: #dbeafe;
                selection-color: #0f172a;
            }
            QHeaderView::section {
                background: #2f5aa6;
                color: white;
                padding: 8px;
                border: none;
                font-weight: 700;
            }
            QPushButton {
                min-height: 34px;
                padding: 6px 14px;
                border-radius: 10px;
            }
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        header = QFrame()
        header.setStyleSheet("QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0f2d5c, stop:1 #2f80ed);border-radius:16px;} QLabel{color:white;} QPushButton{min-height:34px;padding:6px 14px;border:1px solid rgba(255,255,255,0.25);border-radius:10px;background:rgba(255,255,255,0.12);color:white;font-weight:700;} QPushButton:hover{background:rgba(255,255,255,0.20);}")
        header_l = QHBoxLayout(header)
        header_l.setContentsMargins(16, 16, 16, 16)
        title_col = QVBoxLayout()
        lbl = QLabel("تحليل اتجاه المرتبات")
        f = QFont(); f.setPointSize(16); f.setBold(True); lbl.setFont(f)
        self.lbl_sub = QLabel("")
        title_col.addWidget(lbl)
        title_col.addWidget(self.lbl_sub)
        header_l.addLayout(title_col, 1)
        self.btn_update = QPushButton("تحديث")
        self.btn_compare = QPushButton("مقارنة")
        self.btn_ai = QPushButton("تحليلات AI")
        self.btn_excel = QPushButton("Excel")
        self.btn_pdf = QPushButton("PDF")
        self.btn_max = QPushButton("□")
        self.btn_close = QPushButton("إغلاق")
        for b in [self.btn_update, self.btn_compare, self.btn_ai, self.btn_excel, self.btn_pdf, self.btn_max, self.btn_close]:
            header_l.addWidget(b)
        root.addWidget(header)
        filters = QFrame()
        filters.setStyleSheet("QFrame{background:#f8fbff;border:1px solid #dbe7f3;border-radius:12px;} QLabel{color:#334155;} QPushButton,QComboBox{min-height:32px;border:1px solid #cbd5e1;border-radius:10px;background:#fff;padding:4px 10px;}")
        fl = QHBoxLayout(filters)
        fl.setContentsMargins(12,10,12,10)
        self.cmb_month = QComboBox(); self.cmb_month.setMinimumWidth(130)
        self.cmb_months_count = QComboBox(); self.cmb_months_count.addItems(['3','6','12']); self.cmb_months_count.setCurrentText('6')
        self.cmb_category = QComboBox(); self.cmb_category.addItems(['الكل','عادي','طيارين'])
        self.btn_branches = QPushButton('الفروع: الكل')
        fl.addWidget(QLabel('الشهر المرجعي:'))
        fl.addWidget(self.cmb_month)
        fl.addWidget(QLabel('عدد الشهور:'))
        fl.addWidget(self.cmb_months_count)
        fl.addWidget(QLabel('الفئة:'))
        fl.addWidget(self.cmb_category)
        fl.addWidget(QLabel('الفروع:'))
        fl.addWidget(self.btn_branches)
        fl.addStretch(1)
        root.addWidget(filters)
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(10)
        self.kpi_total = self._make_kpi('إجمالي المستحق')
        self.kpi_top = self._make_kpi('أعلى شهر')
        self.kpi_low = self._make_kpi('أقل شهر')
        self.kpi_delta = self._make_kpi('التغير الأخير')
        self.kpi_forecast = self._make_kpi('توقع الشهر القادم')
        self.kpi_ai = self._make_kpi('تنبيهات AI')
        for k in [self.kpi_total, self.kpi_top, self.kpi_low, self.kpi_delta, self.kpi_forecast, self.kpi_ai]:
            kpi_row.addWidget(k)
        root.addLayout(kpi_row)
        body = QHBoxLayout(); body.setSpacing(10)
        left = QVBoxLayout(); left.setSpacing(10)
        self.insights = QTextEdit(); self.insights.setReadOnly(True); self.insights.setMaximumWidth(320)
        self.insights.setStyleSheet('QTextEdit{background:#fffaf0;border:1px solid #f4d8a8;border-radius:12px;padding:10px;color:#7c2d12;font-size:11pt;}')
        left.addWidget(self.insights)
        left.addStretch(1)
        right = QVBoxLayout(); right.setSpacing(10)
        chart_card = QFrame(); chart_card.setStyleSheet('QFrame{background:#ffffff;border:1px solid #dbe7f3;border-radius:14px;}')
        chart_l = QVBoxLayout(chart_card); chart_l.setContentsMargins(12,12,12,12)
        ttl = QLabel('اتجاه إجمالي المستحق خلال الفترة')
        ttl.setStyleSheet('font-size:14pt;font-weight:700;color:#0f172a;')
        chart_l.addWidget(ttl)
        self.chart_view = QChartView(); self.chart_view.setRenderHint(QPainter.Antialiasing); self.chart_view.setMinimumHeight(360); self.chart_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.chart_views.append(self.chart_view)
        chart_l.addWidget(self.chart_view)
        right.addWidget(chart_card, 2)
        tbl_card = QFrame(); tbl_card.setStyleSheet('QFrame{background:#ffffff;border:1px solid #dbe7f3;border-radius:14px;} QTableWidget{border:none;background:#fff;}')
        tbl_l = QVBoxLayout(tbl_card); tbl_l.setContentsMargins(12,12,12,12)
        self.tbl = QTableWidget(0,4)
        self.tbl.setHorizontalHeaderLabels(['الشهر','إجمالي المستحق','التغير','الحالة'])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setSortingEnabled(False)
        tbl_l.addWidget(self.tbl)
        right.addWidget(tbl_card, 1)
        body.addLayout(right, 1)
        body.addLayout(left)
        root.addLayout(body, 1)
        self.btn_update.clicked.connect(self.refresh)
        self.btn_compare.clicked.connect(self._open_compare_dialog)
        self.btn_ai.clicked.connect(self._open_ai_analytics)
        self.btn_branches.clicked.connect(self._pick_branches)
        self.btn_excel.clicked.connect(self.export_excel)
        self.btn_pdf.clicked.connect(lambda: self.export_pdf(self))
        self.btn_max.clicked.connect(self._toggle_maximize)
        self.btn_close.clicked.connect(self.accept)
        self.tbl.cellDoubleClicked.connect(self._on_table_double_click)
    def _make_kpi(self, title):
        card = QFrame()
        card.setStyleSheet('QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ffffff, stop:1 #f5f7fb);border:1px solid #dbe7f3;border-radius:14px;} QLabel#val{font-size:18pt;font-weight:800;color:#0f172a;} QLabel#ttl{font-size:10pt;color:#64748b;}')
        lay = QVBoxLayout(card); lay.setContentsMargins(14,10,14,10)
        val = QLabel('0.00'); val.setObjectName('val')
        ttl = QLabel(title); ttl.setObjectName('ttl')
        lay.addWidget(val)
        lay.addWidget(ttl)
        card._value = val
        return card
    def _load_defaults(self):
        months = self._available_months()
        for m in months:
            self.cmb_month.addItem(m)
        if self.anchor_month and self.cmb_month.findText(self.anchor_month) >= 0:
            self.cmb_month.setCurrentText(self.anchor_month)
        elif self.cmb_month.count():
            self.cmb_month.setCurrentIndex(0)
        if self.category == 'pilot':
            self.cmb_category.setCurrentText('طيارين')
        elif self.category == 'normal':
            self.cmb_category.setCurrentText('عادي')
        else:
            self.cmb_category.setCurrentText('الكل')
        self._selected_branches = list(self.included_branches or ([] if not self.selected_branch else [self.selected_branch]))
        self._excluded_branches = list(self.excluded_branches or [])
        self._update_branches_button()
    def _available_months(self):
        with self.session_factory() as s:
            rows = s.execute(select(PayrollRun.month).distinct().order_by(PayrollRun.month.desc())).all()
            return [str(r[0]) for r in rows if r[0]]
    def _months_back(self, anchor: str, count: int):
        try:
            dt = datetime.strptime(anchor + '-01', '%Y-%m-%d')
        except Exception:
            return []
        out=[]
        for i in range(count-1, -1, -1):
            mdt = dt.replace(day=1)
            year = mdt.year
            month = mdt.month - i
            while month <= 0:
                month += 12; year -= 1
            while month > 12:
                month -= 12; year += 1
            out.append(f'{year:04d}-{month:02d}')
        return out
    def _normalize(self, t):
        return normalize_branch_name(t or '') or ''
    def _branch_allowed(self, br):
        n = self._normalize(br)
        if not n:
            return False
        selected = {self._normalize(x) for x in self._selected_branches if self._normalize(x)}
        excluded = {self._normalize(x) for x in self._excluded_branches if self._normalize(x)}
        if selected and n not in selected:
            return False
        if excluded and n in excluded:
            return False
        return True
    def _pick_branches(self):
        selected = self._selected_branches or ([self.selected_branch] if self.selected_branch else [])
        dlg = _BranchMultiSelectDialog(self, 'اختيار الفروع', self.all_branches, selected)
        dlg.setStyleSheet("QDialog { background-color: #f6f8fb; color: #111827; } QLabel { color: #334155; background: transparent; } QLineEdit { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 10px; } QListWidget { background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 8px; outline: 0; } QListWidget::item { background-color: #ffffff; color: #111827; padding: 6px 8px; border-bottom: 1px solid #eef2f7; } QListWidget::item:selected { background-color: #dbeafe; color: #111827; } QPushButton { background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 12px; min-height: 32px; } QPushButton#primaryBtn { background-color: #2563eb; color: white; border: 1px solid #2563eb; font-weight: 600; }")
        if dlg.exec():
            self._selected_branches = dlg.selected_branches()
            self._update_branches_button()
            self.refresh()
    def _update_branches_button(self):
        vals = [b for b in (self._selected_branches or []) if b]
        if not vals:
            self.btn_branches.setText('الفروع: الكل')
            self.btn_branches.setToolTip('كل الفروع')
        elif len(vals) == 1:
            self.btn_branches.setText(f'الفروع: {vals[0]}')
            self.btn_branches.setToolTip(vals[0])
        else:
            self.btn_branches.setText(f'الفروع: {len(vals)} مختارة')
            self.btn_branches.setToolTip('، '.join(vals))
    def _selected_category_key(self):
        t=self.cmb_category.currentText().strip()
        if t=='عادي': return 'normal'
        if t=='طيارين': return 'pilot'
        return None
    def _cache_scope_key(self):
        selected = '|'.join(sorted(self._normalize(x) for x in (self._selected_branches or []) if self._normalize(x)))
        excluded = '|'.join(sorted(self._normalize(x) for x in (self._excluded_branches or []) if self._normalize(x)))
        return selected, excluded
    def _query_rows(self):
        anchor = self.cmb_month.currentText().strip()
        count = int(self.cmb_months_count.currentText() or '6')
        cat = self._selected_category_key()
        selected, excluded = self._cache_scope_key()
        cache_key = (anchor, count, cat or 'all', selected, excluded)
        if cache_key in self._rows_cache:
            return list(self._rows_cache[cache_key])
        months = self._months_back(anchor, count)
        rows=[]
        with self.session_factory() as s:
            for m in months:
                q = (
                    select(
                        PayrollRun.month,
                        PayrollLine.total_due,
                        PayrollLine.branch_snapshot,
                    )
                    .join(PayrollLine, PayrollRun.id == PayrollLine.payroll_run_id)
                    .where(PayrollRun.month == m)
                )
                if cat == 'normal':
                    q = q.where(or_(PayrollLine.category.is_(None), PayrollLine.category == '', PayrollLine.category == 'normal'))
                elif cat == 'pilot':
                    q = q.where(PayrollLine.category == 'pilot')
                total = 0.0
                for month, total_due, br in s.execute(q).all():
                    if self._branch_allowed(br):
                        total += float(total_due or 0.0)
                rows.append((m, total))
        self._rows_cache[cache_key] = list(rows)
        return rows

    def _month_branch_rows(self, month: str):
        cat = self._selected_category_key()
        branch_totals = defaultdict(float)
        with self.session_factory() as s:
            q = (
                select(
                    PayrollLine.branch_snapshot,
                    func.sum(PayrollLine.total_due),
                )
                .join(PayrollRun, PayrollRun.id == PayrollLine.payroll_run_id)
                .where(PayrollRun.month == month)
                .group_by(PayrollLine.branch_snapshot)
            )
            if cat == 'normal':
                q = q.where(or_(PayrollLine.category.is_(None), PayrollLine.category == '', PayrollLine.category == 'normal'))
            elif cat == 'pilot':
                q = q.where(PayrollLine.category == 'pilot')
            for br, total_due in s.execute(q).all():
                br_name = normalize_branch_name(br or '') or 'غير محدد'
                if self._branch_allowed(br_name):
                    branch_totals[br_name] += float(total_due or 0.0)
        return sorted(branch_totals.items(), key=lambda x: x[1], reverse=True)

    def _month_employee_rows(self, month: str):
        cat = self._selected_category_key()
        latest = {}
        with self.session_factory() as s:
            q = (
                select(
                    PayrollLine.employee_id,
                    Employee.code,
                    Employee.name,
                    PayrollLine.branch_snapshot,
                    PayrollLine.base_salary,
                    PayrollLine.total_due,
                    PayrollLine.app_amount,
                    PayrollLine.fellowship,
                    PayrollLine.commission,
                    PayrollLine.insurance_deduction,
                    PayrollLine.category,
                    PayrollRun.id,
                )
                .join(PayrollRun, PayrollRun.id == PayrollLine.payroll_run_id)
                .outerjoin(Employee, Employee.id == PayrollLine.employee_id)
                .where(PayrollRun.month == month)
                .order_by(PayrollLine.employee_id.asc(), PayrollRun.id.desc(), PayrollLine.id.desc())
            )
            if cat == 'normal':
                q = q.where(or_(PayrollLine.category.is_(None), PayrollLine.category == '', PayrollLine.category == 'normal'))
            elif cat == 'pilot':
                q = q.where(PayrollLine.category == 'pilot')
            for emp_id, code, name, br, base_salary, total_due, app_amount, fellowship, commission, insurance_deduction, _cat, _run_id in s.execute(q).all():
                emp_id = int(emp_id or 0)
                if not emp_id or emp_id in latest or not self._branch_allowed(br):
                    continue
                latest[emp_id] = {
                    'employee_id': emp_id,
                    'code': str(code or ''),
                    'name': str(name or 'غير محدد'),
                    'branch': normalize_branch_name(br or '') or 'غير محدد',
                    'basic_salary': float(base_salary or 0.0),
                    'total_due': float(total_due or 0.0),
                    'app_amount': float(app_amount or 0.0),
                    'fellowship': float(fellowship or 0.0),
                    'commission': float(commission or 0.0),
                    'insurance_deduction': float(insurance_deduction or 0.0),
                }

            adv_q = (
                select(
                    Advance.employee_id,
                    func.sum(case((Advance.kind == 'daily', Advance.amount), else_=0.0)),
                    func.sum(case((Advance.kind == 'day20', Advance.amount), else_=0.0)),
                )
                .where(func.strftime('%Y-%m', Advance.day) == month)
                .group_by(Advance.employee_id)
            )
            adv_rows = {
                int(emp_id): (float(daily_amt or 0.0), float(day20_amt or 0.0))
                for emp_id, daily_amt, day20_amt in s.execute(adv_q).all()
                if int(emp_id or 0) in latest
            }
        rows = []
        for emp_id, r in latest.items():
            adv_daily, adv_day20 = adv_rows.get(emp_id, (0.0, 0.0))
            row = dict(r)
            row.update({
                'adv_daily': float(adv_daily or 0.0),
                'adv_day20': float(adv_day20 or 0.0),
            })
            row['actual_paid_out'] = float(row['total_due']) + float(row['adv_daily']) + float(row['adv_day20'])
            rows.append(row)
        rows.sort(key=lambda x: x.get('total_due', 0.0), reverse=True)
        return rows
    def _month_detail(self, month: str):
        cat = self._selected_category_key()
        selected, excluded = self._cache_scope_key()
        cache_key = (month, cat or 'all', selected, excluded)
        if cache_key in self._month_detail_cache:
            return dict(self._month_detail_cache[cache_key])
        emp_rows = self._month_employee_rows(month)
        branch_rows = self._month_branch_rows(month)
        employee_totals = []
        summary = {
            'gross_basic_total': 0.0,
            'total_due_total': 0.0,
            'actual_paid_out_total': 0.0,
            'app_amount_total': 0.0,
            'fellowship_total': 0.0,
            'insurance_total': 0.0,
            'commission_total': 0.0,
            'adv_daily_total': 0.0,
            'adv_day20_total': 0.0,
        }
        for row in emp_rows:
            total_due = float(row.get('total_due', 0.0) or 0.0)
            employee_totals.append(((row.get('code', ''), row.get('name', 'غير محدد'), row.get('branch', 'غير محدد')), total_due))
            summary['gross_basic_total'] += float(row.get('basic_salary', 0.0) or 0.0)
            summary['total_due_total'] += total_due
            summary['actual_paid_out_total'] += float(row.get('actual_paid_out', 0.0) or 0.0)
            summary['app_amount_total'] += float(row.get('app_amount', 0.0) or 0.0)
            summary['fellowship_total'] += float(row.get('fellowship', 0.0) or 0.0)
            summary['insurance_total'] += float(row.get('insurance_deduction', 0.0) or 0.0)
            summary['commission_total'] += float(row.get('commission', 0.0) or 0.0)
            summary['adv_daily_total'] += float(row.get('adv_daily', 0.0) or 0.0)
            summary['adv_day20_total'] += float(row.get('adv_day20', 0.0) or 0.0)
        data = {
            'branches': list(branch_rows),
            'employees': sorted(employee_totals, key=lambda x: x[1], reverse=True),
            'employee_rows': emp_rows,
            'summary': summary,
        }
        self._month_detail_cache[cache_key] = dict(data)
        return data
    def _forecast_next_value(self, rows):
        vals = [float(v or 0.0) for _, v in (rows or [])]
        if not vals:
            return 0.0
        if len(vals) == 1:
            return vals[0]
        deltas = [vals[i] - vals[i-1] for i in range(1, len(vals))]
        avg_delta = sum(deltas) / len(deltas) if deltas else 0.0
        forecast = vals[-1] + avg_delta
        return max(0.0, float(forecast))
    def _next_month_label(self, month_text: str):
        try:
            dt = datetime.strptime((month_text or '').strip() + '-01', '%Y-%m-%d')
            year = dt.year + (1 if dt.month == 12 else 0)
            month = 1 if dt.month == 12 else dt.month + 1
            return f'{year:04d}-{month:02d}'
        except Exception:
            return 'الشهر القادم'
    def _top_impact_analysis(self, prev_month: str, cur_month: str, limit: int = 3):
        prev_d = self._month_detail(prev_month) if prev_month else {'branches': []}
        cur_d = self._month_detail(cur_month) if cur_month else {'branches': []}
        prev_br = dict(prev_d.get('branches', []))
        cur_br = dict(cur_d.get('branches', []))
        impacts = []
        for br in set(prev_br) | set(cur_br):
            diff = float(cur_br.get(br, 0.0)) - float(prev_br.get(br, 0.0))
            impacts.append((br, diff, float(prev_br.get(br, 0.0)), float(cur_br.get(br, 0.0))))
        impacts.sort(key=lambda x: abs(x[1]), reverse=True)
        return impacts[:max(1, int(limit or 3))]

    def _month_index_map(self):
        return {str(m): i for i, (m, _v) in enumerate(self._current_rows or [])}

    def _filtered_rows_between(self, from_month: str, to_month: str):
        rows = list(self._current_rows or [])
        if not rows:
            return []
        fm = (from_month or '').strip()
        tm = (to_month or '').strip()
        if not fm and not tm:
            return rows
        if not fm:
            fm = str(rows[0][0])
        if not tm:
            tm = str(rows[-1][0])
        if fm > tm:
            fm, tm = tm, fm
        out = []
        for month, value in rows:
            month = str(month or '').strip()
            if not month:
                continue
            if fm <= month <= tm:
                out.append((month, float(value or 0.0)))
        return out
    def _detect_anomalies(self, rows):
        key = tuple((str(m), float(v or 0.0)) for m, v in (rows or []))
        if key in self._anomaly_cache:
            cached = self._anomaly_cache[key]
            return {
                'by_month': dict(cached.get('by_month', {})),
                'top': list(cached.get('top', [])),
                'count': int(cached.get('count', 0)),
            }
        vals = [float(v or 0.0) for _m, v in (rows or [])]
        months = [str(m) for m, _v in (rows or [])]
        by_month = {}
        if not vals:
            out = {'by_month': {}, 'top': [], 'count': 0}
            self._anomaly_cache[key] = dict(out)
            return out
        avg = sum(vals) / len(vals)
        variance = sum((v - avg) ** 2 for v in vals) / max(1, len(vals))
        std = variance ** 0.5
        delta_vals = [vals[i] - vals[i - 1] for i in range(1, len(vals))]
        avg_abs_delta = (sum(abs(x) for x in delta_vals) / len(delta_vals)) if delta_vals else 0.0
        base_floor = max(avg * 0.10, 1.0)
        for i, month in enumerate(months):
            v = vals[i]
            reasons = []
            severity = 0.0
            prev_v = vals[i - 1] if i > 0 else None
            if prev_v is not None:
                diff = v - prev_v
                pct = ((diff / prev_v) * 100.0) if prev_v else (100.0 if diff else 0.0)
                if prev_v > base_floor and v <= 1.0:
                    reasons.append(f'شهر شبه صفري بعد شهر نشط ({pct:.1f}%)')
                    severity = max(severity, abs(pct))
                if abs(pct) >= 35.0 and abs(diff) >= max(avg_abs_delta * 1.25, avg * 0.08, 2500.0):
                    reasons.append(('قفزة' if diff > 0 else 'هبوط') + f' حاد ({pct:.1f}%)')
                    severity = max(severity, abs(pct))
            if std > 0 and abs(v - avg) >= std * 1.75 and abs(v - avg) >= max(avg * 0.12, 2500.0):
                sign = 'أعلى' if v > avg else 'أقل'
                reasons.append(f'{sign} من المتوسط التاريخي بشكل غير معتاد')
                severity = max(severity, abs(v - avg) / std * 25.0)
            local_window = vals[max(0, i - 3):i]
            if local_window:
                local_avg = sum(local_window) / len(local_window)
                if local_avg > base_floor:
                    local_pct = ((v - local_avg) / local_avg) * 100.0
                    if abs(local_pct) >= 30.0 and abs(v - local_avg) >= max(avg * 0.08, 2000.0):
                        reasons.append(f'انحراف واضح عن آخر {len(local_window)} شهر ({local_pct:.1f}%)')
                        severity = max(severity, abs(local_pct))
            if reasons:
                uniq = []
                for r in reasons:
                    if r not in uniq:
                        uniq.append(r)
                level = 'مرتفع' if severity >= 60 else ('متوسط' if severity >= 35 else 'مراقبة')
                by_month[month] = {'level': level, 'severity': float(severity), 'reasons': uniq[:3]}
        top = sorted(by_month.items(), key=lambda kv: kv[1].get('severity', 0.0), reverse=True)
        out = {'by_month': by_month, 'top': top[:5], 'count': len(by_month)}
        self._anomaly_cache[key] = {'by_month': dict(by_month), 'top': list(out['top']), 'count': out['count']}
        return out
    def _branch_anomalies_for_month(self, month: str, history_depth: int = 3, limit: int = 4):
        month = (month or '').strip()
        idx_map = self._month_index_map()
        if month not in idx_map:
            return []
        idx = idx_map[month]
        if idx <= 0:
            return []
        prev_months = [m for m, _v in self._current_rows[max(0, idx - history_depth):idx]]
        if not prev_months:
            return []
        cur = dict(self._month_detail(month).get('branches', []))
        history = [dict(self._month_detail(m).get('branches', [])) for m in prev_months]
        out = []
        for br, cur_val in cur.items():
            hist_vals = [float(h.get(br, 0.0)) for h in history]
            if not hist_vals:
                continue
            hist_avg = sum(hist_vals) / len(hist_vals)
            diff = float(cur_val or 0.0) - hist_avg
            pct = ((diff / hist_avg) * 100.0) if hist_avg else (100.0 if diff else 0.0)
            if abs(pct) >= 30.0 and abs(diff) >= max(hist_avg * 0.12, 1500.0):
                out.append((br, float(cur_val or 0.0), hist_avg, diff, pct))
        out.sort(key=lambda x: abs(x[4]), reverse=True)
        return out[:max(1, int(limit or 4))]
    def _anomaly_summary_html(self, rows):
        report = self._detect_anomalies(rows)
        if not report.get('count'):
            return "<b>AI-1 Auto Anomaly Detection</b><br>• لا توجد شذوذات قوية ضمن الفترة الحالية.<br>", report
        lines = []
        for month, info in report.get('top', [])[:3]:
            badge_color = '#b42318' if info.get('level') == 'مرتفع' else ('#b54708' if info.get('level') == 'متوسط' else '#0369a1')
            reasons = ' | '.join(info.get('reasons', [])[:2])
            lines.append(f"• <b>{month}</b>: <span style='color:{badge_color}'><b>{info.get('level')}</b></span> — {reasons}<br>")
        return "<b>AI-1 Auto Anomaly Detection</b><br>" + ''.join(lines), report
    def _generate_cost_suggestions(self, rows):
        suggestions = []
        rows = list(rows or [])
        if len(rows) < 2:
            return suggestions
        prev_month, prev_total = rows[-2]
        cur_month, cur_total = rows[-1]
        prev_total = float(prev_total or 0.0)
        cur_total = float(cur_total or 0.0)
        diff = cur_total - prev_total
        change_pct = ((diff / prev_total) * 100.0) if prev_total else (100.0 if diff > 0 else 0.0)

        # Main branch drivers between the last two months
        impacts = self._top_impact_analysis(prev_month, cur_month, 5)
        if change_pct >= 12.0 and diff > 0:
            if impacts:
                top_br, top_diff, prev_v, cur_v = impacts[0]
                share = ((top_diff / diff) * 100.0) if diff else 0.0
                suggestions.append(
                    f"• الزيادة الأخيرة في <b>{cur_month}</b> بلغت <b>{change_pct:.1f}%</b>، وأعلى مساهم هو <b>{top_br}</b> بقيمة <b>{_fmt_money(top_diff)}</b> ({share:.1f}% من الزيادة). راجع تشغيل هذا الفرع أولًا.<br>"
                )
            else:
                suggestions.append(
                    f"• يوجد ارتفاع ملحوظ في <b>{cur_month}</b> بمقدار <b>{_fmt_money(diff)}</b>. ابدأ بمراجعة الفروع الأعلى تكلفة خلال هذا الشهر.<br>"
                )
        elif change_pct <= -12.0 and diff < 0:
            suggestions.append(
                f"• هناك هبوط واضح في <b>{cur_month}</b> بمقدار <b>{_fmt_money(abs(diff))}</b>. تأكد أن الانخفاض ليس بسبب نقص بيانات أو إسقاط فرع من التحليل.<br>"
            )

        # Historical pressure check
        hist = [float(v or 0.0) for _, v in rows[:-1]]
        hist_avg = (sum(hist) / len(hist)) if hist else 0.0
        if hist_avg and cur_total > hist_avg * 1.18:
            over = cur_total - hist_avg
            suggestions.append(
                f"• إجمالي <b>{cur_month}</b> أعلى من المتوسط التاريخي بمقدار <b>{_fmt_money(over)}</b>. فعّل مراجعة الحوافز والبدلات والفروع الأعلى مساهمة في الزيادة.<br>"
            )

        # Branch anomaly based recommendations for latest month
        latest_branch_anomalies = self._branch_anomalies_for_month(cur_month, 3, 3)
        if latest_branch_anomalies:
            br, cur_v, avg_v, _diff, pct = latest_branch_anomalies[0]
            suggestions.append(
                f"• الفرع <b>{br}</b> أعلى من متوسطه التاريخي بنسبة <b>{pct:+.1f}%</b> في <b>{cur_month}</b>. يفضّل مراجعة المناوبات، الإضافي، وأي تعيينات حديثة بهذا الفرع.<br>"
            )

        # Sustained trend recommendation
        if len(rows) >= 4 and rows[-1][1] > rows[-2][1] > rows[-3][1]:
            suggestions.append(
                "• الاتجاه صاعد لثلاث قراءات متتالية. الأفضل تنفيذ مراجعة شهرية استباقية قبل أن تتحول الزيادة إلى نمط ثابت يصعب خفضه.<br>"
            )

        # Remove duplicates while preserving order
        out = []
        seen = set()
        for s in suggestions:
            if s not in seen:
                out.append(s)
                seen.add(s)
        return out[:4]
    def _behavior_intelligence(self, rows):
        rows = [(str(m), float(v or 0.0)) for m, v in (rows or [])]
        if not rows:
            return {
                'label': 'غير كاف', 'tone': 'محايد', 'color': '#64748b', 'risk': 'منخفض',
                'summary': 'لا توجد بيانات كافية لتحليل سلوك المرتبات.',
                'details': [], 'score': 0.0,
            }
        vals = [v for _, v in rows]
        n = len(vals)
        avg = (sum(vals) / n) if n else 0.0
        if n > 1:
            variance = sum((v - avg) ** 2 for v in vals) / n
            std = variance ** 0.5
            deltas = [vals[i] - vals[i - 1] for i in range(1, n)]
            pos = sum(1 for d in deltas if d > 0)
            neg = sum(1 for d in deltas if d < 0)
            flat = sum(1 for d in deltas if abs(d) < max(avg * 0.01, 250.0))
            change_pct = ((vals[-1] - vals[0]) / vals[0] * 100.0) if vals[0] else (100.0 if vals[-1] > 0 else 0.0)
            avg_abs_delta = (sum(abs(d) for d in deltas) / len(deltas)) if deltas else 0.0
        else:
            std = 0.0
            deltas = []
            pos = neg = flat = 0
            change_pct = 0.0
            avg_abs_delta = 0.0
        cv = (std / avg) if avg else 0.0
        label = 'مستقر'
        tone = 'مطمئن'
        color = '#047857'
        risk = 'منخفض'
        score = 15.0
        details = []
        if n >= 4:
            recent = vals[-3:]
            if recent[0] < recent[1] < recent[2] and change_pct >= 15.0:
                label = 'نمو سريع'
                tone = 'تصاعدي'
                color = '#1d4ed8'
                risk = 'متوسط'
                score = 55.0
                details.append('آخر 3 أشهر في صعود متتابع')
            elif recent[0] > recent[1] > recent[2] and change_pct <= -12.0:
                label = 'انكماش'
                tone = 'هابط'
                color = '#b45309'
                risk = 'متوسط'
                score = 52.0
                details.append('آخر 3 أشهر في هبوط متتابع')
        if cv >= 0.30 or (avg_abs_delta >= max(avg * 0.15, 3000.0) and len(deltas) >= 2 and pos and neg):
            label = 'متذبذب'
            tone = 'متقلب'
            color = '#b45309'
            risk = 'متوسط'
            score = max(score, 62.0)
            details.append('تذبذب أعلى من المعتاد مقارنة بالمتوسط')
        if any(v <= 1.0 for v in vals[-2:]) and max(vals) > 5000.0:
            label = 'خطر'
            tone = 'حرج'
            color = '#b42318'
            risk = 'مرتفع'
            score = max(score, 88.0)
            details.append('هناك شهر شبه صفري رغم وجود نشاط تاريخي')
        if abs(change_pct) <= 6.0 and cv <= 0.10 and flat >= max(1, len(deltas) // 2):
            label = 'مستقر'
            tone = 'مطمئن'
            color = '#047857'
            risk = 'منخفض'
            score = min(score, 22.0)
            details.append('الحركة العامة محدودة حول المتوسط')
        elif change_pct >= 18.0 and cv < 0.25 and label not in ('متذبذب', 'خطر'):
            label = 'نمو سريع'
            tone = 'تصاعدي'
            color = '#1d4ed8'
            risk = 'متوسط'
            score = max(score, 58.0)
            details.append('النمو العام أعلى من الطبيعي خلال الفترة')
        details.append(f'التغير الكلي عبر الفترة: {change_pct:+.1f}%')
        details.append(f'معامل التذبذب: {cv:.2f}')
        if deltas:
            details.append(f'أشهر الصعود: {pos} | الهبوط: {neg} | الثبات: {flat}')
        summary = {
            'مستقر': 'سلوك الرواتب مستقر نسبيًا، والقراءة الحالية لا تشير إلى ضغط غير طبيعي.',
            'نمو سريع': 'سلوك الرواتب تصاعدي بسرعة واضحة ويحتاج متابعة حتى لا يتحول إلى ضغط تكلفة دائم.',
            'متذبذب': 'سلوك الرواتب متذبذب؛ يلزم فحص الأشهر أو الفروع التي صنعت القفزات والهبوطات.',
            'انكماش': 'سلوك الرواتب يميل للهبوط؛ راجع هل هذا تحسن فعلي أم نقص بيانات/تراجع تشغيلي.',
            'خطر': 'سلوك الرواتب يحمل إشارة خطر واضحة ويحتاج مراجعة فورية قبل اعتماد القراءة.',
            'غير كاف': 'البيانات الحالية غير كافية لقراءة سلوك الرواتب بدقة.',
        }.get(label, 'تم تحليل سلوك الرواتب.')
        return {
            'label': label,
            'tone': tone,
            'color': color,
            'risk': risk,
            'summary': summary,
            'details': details,
            'score': float(score),
            'avg': float(avg),
            'cv': float(cv),
            'change_pct': float(change_pct),
        }
    def _ai3_summary_html(self, rows):
        profile = self._behavior_intelligence(rows)
        color = profile.get('color', '#64748b')
        details = ''.join(f"• {d}<br>" for d in profile.get('details', [])[:4])
        html = (
            f"<b>AI-3 Payroll Behavior Intelligence</b><br>"
            f"• التصنيف: <span style='color:{color}'><b>{profile.get('label', '-')}</b></span><br>"
            f"• مستوى المخاطر: <b>{profile.get('risk', '-')}</b><br>"
            f"• القراءة التنفيذية: {profile.get('summary', '')}<br>"
            f"{details}"
        )
        return html, profile
    def _compare_behavior_summary(self, month_a: str, a_val: float, month_b: str, b_val: float):
        delta = float(b_val or 0.0) - float(a_val or 0.0)
        pct = ((delta / float(a_val or 0.0)) * 100.0) if float(a_val or 0.0) else (100.0 if delta else 0.0)
        if abs(pct) <= 5.0:
            label = 'مستقر'
            text = 'الفترتان متقاربتان، ولا يوجد تغير جوهري يحتاج تدخلًا مباشرًا.'
            color = '#047857'
        elif pct >= 15.0:
            label = 'ضغط صاعد'
            text = 'الفترة B أعلى بوضوح من الفترة A، وتستحق مراجعة أسباب الزيادة قبل تثبيتها كنمط.'
            color = '#1d4ed8'
        elif pct <= -15.0:
            label = 'انخفاض قوي'
            text = 'الفترة B أقل بوضوح من الفترة A؛ تأكد هل هذا تحسن تكلفة أم نقص بيانات/تراجع نشاط.'
            color = '#b45309'
        else:
            label = 'تغير متوسط'
            text = 'هناك تغير متوسط بين الفترتين، لكن ليس بدرجة أزمة.'
            color = '#92400e'
        return {'label': label, 'text': text, 'color': color, 'pct': float(pct), 'delta': float(delta)}
    def refresh(self):
        self._current_rows = self._query_rows()
        self.lbl_sub.setText(f"الشهر المرجعي: {self.cmb_month.currentText()} | الفئة: {self.cmb_category.currentText()} | {self.btn_branches.text()}")
        total_all = sum(v for _, v in self._current_rows)
        top = max(self._current_rows, key=lambda x: x[1]) if self._current_rows else ('-',0.0)
        low = min(self._current_rows, key=lambda x: x[1]) if self._current_rows else ('-',0.0)
        delta = 0.0
        avg = (total_all / len(self._current_rows)) if self._current_rows else 0.0
        growth_pct = 0.0
        if len(self._current_rows) >= 2:
            delta = self._current_rows[-1][1] - self._current_rows[-2][1]
            prev = float(self._current_rows[-2][1] or 0.0)
            growth_pct = ((delta / prev) * 100.0) if prev else (100.0 if delta else 0.0)
        direction = 'صاعد' if delta > 0 else ('هابط' if delta < 0 else 'ثابت')
        positive = sum(1 for i in range(1, len(self._current_rows)) if self._current_rows[i][1] > self._current_rows[i-1][1])
        negative = sum(1 for i in range(1, len(self._current_rows)) if self._current_rows[i][1] < self._current_rows[i-1][1])
        forecast = self._forecast_next_value(self._current_rows)
        forecast_month = self._next_month_label(self._current_rows[-1][0] if self._current_rows else '')
        impacts = self._top_impact_analysis(self._current_rows[-2][0] if len(self._current_rows) >= 2 else '', self._current_rows[-1][0] if self._current_rows else '', 3)
        impact_html = ''.join(
            f"• <b>{br}</b>: {_fmt_money(diff)} <span style='color:#64748b'>({_fmt_money(prev_v)} → {_fmt_money(cur_v)})</span><br>"
            for br, diff, prev_v, cur_v in impacts
        ) or "• لا يوجد تأثيرات كافية بعد.<br>"
        anomaly_html, anomaly_report = self._anomaly_summary_html(self._current_rows)
        ai3_html, ai3_profile = self._ai3_summary_html(self._current_rows)
        cost_suggestions_html = ''.join(self._generate_cost_suggestions(self._current_rows)) or "• لا توجد توصيات قوية لتقليل التكلفة ضمن البيانات الحالية.<br>"
        latest_month = self._current_rows[-1][0] if self._current_rows else ''
        latest_detail = self._month_detail(latest_month) if latest_month else {'summary': {}}
        latest_summary = latest_detail.get('summary', {}) or {}
        latest_branch_anomalies = self._branch_anomalies_for_month(latest_month, 3, 3)
        branch_anomaly_html = ''.join(
            f"• <b>{br}</b>: {_fmt_money(cur_v)} مقابل متوسط {_fmt_money(avg_v)} <span style='color:#64748b'>({pct:+.1f}%)</span><br>"
            for br, cur_v, avg_v, _diff, pct in latest_branch_anomalies
        ) or "• لا يوجد شذوذ قوي على مستوى الفروع في آخر شهر.<br>"
        self.kpi_total._value.setText(_fmt_money(total_all))
        self.kpi_top._value.setText(f"{top[0]} — {_fmt_money(top[1])}")
        self.kpi_low._value.setText(f"{low[0]} — {_fmt_money(low[1])}")
        self.kpi_delta._value.setText(f"{_fmt_money(delta)} | {growth_pct:.1f}%")
        self.kpi_forecast._value.setText(f"{forecast_month} — {_fmt_money(forecast)}")
        self.kpi_ai._value.setText(f"{anomaly_report.get('count', 0)} | {ai3_profile.get('label', '-') }")
        self.insights.setHtml(
            f"<b>Smart Insights</b><br>"
            f"• أعلى شهر: <b>{top[0]}</b> بقيمة <b>{_fmt_money(top[1])}</b><br>"
            f"• أقل شهر: <b>{low[0]}</b> بقيمة <b>{_fmt_money(low[1])}</b><br>"
            f"• متوسط الفترة: <b>{_fmt_money(avg)}</b><br>"
            f"• اتجاه آخر حركة: <b>{direction}</b> ({_fmt_money(delta)} / {growth_pct:.1f}%)<br>"
            f"• الأشهر الصاعدة: <b>{positive}</b> | الهابطة: <b>{negative}</b><br>"
            f"• التوقع البسيط للشهر القادم <b>{forecast_month}</b>: <b>{_fmt_money(forecast)}</b><br>"
            f"• إجمالي الفترة التحليلية (إجمالي المستحق): <b>{_fmt_money(total_all)}</b><br>"
            f"• {latest_month or '-'} — إجمالي المرتبات الأساسية: <b>{_fmt_money(latest_summary.get('gross_basic_total', 0.0))}</b><br>"
            f"• {latest_month or '-'} — المرتبات الفعلية الخارجة خلال الشهر: <b>{_fmt_money(latest_summary.get('actual_paid_out_total', 0.0))}</b><br><br>"
            f"<b>Top Impact Analysis</b><br>{impact_html}<br>"
            f"{anomaly_html}<br>"
            f"{ai3_html}<br>"
            f"<b>AI-2 Cost Reduction Suggestions</b><br>{cost_suggestions_html}<br>"
            f"<b>AI Branch Check — آخر شهر</b><br>{branch_anomaly_html}"
            f"• دبل كليك على أي شهر لعرض تفصيل الشهر بالمكونات الكاملة."
        )
        self._fill_table()
        self._build_chart()
    def _fill_table(self):
        rows = self._current_rows
        anomaly_by_month = self._detect_anomalies(rows).get('by_month', {})
        self.tbl.setRowCount(len(rows))
        prev = None
        for r, (m, val) in enumerate(rows):
            delta = 0.0 if prev is None else (val - prev)
            status = 'موجب' if delta > 0 else ('سالب' if delta < 0 else 'ثابت')
            if m in anomaly_by_month:
                status += f" | AI-{anomaly_by_month[m].get('level', 'مراقبة')}"
            prev = val
            values = [m, _fmt_money(val), _fmt_money(delta), status]
            for c, x in enumerate(values):
                it = QTableWidgetItem(str(x))
                it.setTextAlignment(Qt.AlignCenter)
                if c == 0:
                    it.setData(Qt.UserRole, m)
                elif c == 1:
                    it.setData(Qt.UserRole, float(val or 0.0))
                elif c == 2:
                    it.setData(Qt.UserRole, float(delta or 0.0))
                self.tbl.setItem(r, c, it)
        for r in range(self.tbl.rowCount()):
            delta_item = self.tbl.item(r, 2)
            if not delta_item:
                continue
            delta_val = float(delta_item.data(Qt.UserRole) or 0.0)
            month_item = self.tbl.item(r, 0)
            month_key = str(month_item.data(Qt.UserRole) if month_item else '')
            anomaly = anomaly_by_month.get(month_key)
            if anomaly:
                if anomaly.get('level') == 'مرتفع':
                    row_color, fg = QColor('#fff1f2'), QColor('#991b1b')
                elif anomaly.get('level') == 'متوسط':
                    row_color, fg = QColor('#fff7ed'), QColor('#9a3412')
                else:
                    row_color, fg = QColor('#eff6ff'), QColor('#1d4ed8')
            elif delta_val > 0:
                row_color, fg = QColor('#e8fff3'), QColor('#047857')
            elif delta_val < 0:
                row_color, fg = QColor('#fff1f2'), QColor('#b42318')
            else:
                row_color, fg = QColor('#f8fafc'), QColor('#64748b')
            for c in range(self.tbl.columnCount()):
                item = self.tbl.item(r, c)
                if item:
                    item.setBackground(row_color)
                    item.setForeground(fg)
                    if c in (2, 3):
                        f = item.font()
                        f.setBold(True)
                        item.setFont(f)
    def _on_table_double_click(self, row: int, _col: int):
        try:
            it = self.tbl.item(row, 0)
            month = (it.data(Qt.UserRole) if it else None) or (it.text() if it else '')
            if month:
                self._open_month_drilldown(str(month))
        except Exception:
            pass
    def _build_chart(self):
        chart = QChart()
        chart.layout().setContentsMargins(0,0,0,0)
        chart.setMargins(QMargins(0,0,0,0))
        chart.legend().setVisible(True)
        bar_series = QBarSeries(); line_series = QLineSeries(); cats=[]
        bars = QBarSet('إجمالي المستحق'); bars.setColor(QColor('#2F80ED'))
        deltas = QBarSet('التغير'); deltas.setColor(QColor('#27AE60'))
        prev = None
        month_map = {}
        for i, (m, val) in enumerate(self._current_rows):
            cats.append(m)
            month_map[i] = m
            bars.append(val)
            delta = 0.0 if prev is None else (val - prev)
            deltas.append(delta)
            line_series.append(i, val)
            prev = val
        line_series.setName('اتجاه')
        pen = QPen(QColor('#0f766e')); pen.setWidth(3); line_series.setPen(pen)
        line_series.setPointsVisible(True)
        line_series.setPointLabelsVisible(True)
        line_series.setPointLabelsFormat('@yPoint')
        try:
            line_series.clicked.connect(lambda point: self._open_month_drilldown(month_map.get(int(round(point.x())), '')))
        except Exception:
            pass
        bar_series.append(bars); bar_series.append(deltas)
        try:
            bar_series.setLabelsVisible(True)
            bar_series.setLabelsPosition(QAbstractBarSeries.LabelsOutsideEnd)
            bar_series.setLabelsFormat('@value')
        except Exception:
            pass
        chart.addSeries(bar_series); chart.addSeries(line_series)
        axis_x = QBarCategoryAxis(); axis_x.append(cats)
        axis_y = QValueAxis(); axis_y.setLabelsVisible(True); axis_y.setLabelFormat('%0.0f')
        all_vals = [float(v or 0.0) for _, v in self._current_rows]
        deltas_vals = [0.0] + [float(self._current_rows[i][1] or 0.0) - float(self._current_rows[i-1][1] or 0.0) for i in range(1, len(self._current_rows))]
        spread_vals = all_vals + deltas_vals + [1.0]
        min_val = min(spread_vals)
        max_val = max(spread_vals)
        span = max(abs(max_val - min_val), max(abs(min_val), abs(max_val), 1.0))
        axis_y.setRange(min(0.0, min_val - span * 0.18), max_val + span * 0.22)
        chart.addAxis(axis_x, Qt.AlignBottom); chart.addAxis(axis_y, Qt.AlignLeft)
        bar_series.attachAxis(axis_x); bar_series.attachAxis(axis_y)
        line_series.attachAxis(axis_x); line_series.attachAxis(axis_y)
        chart.setTitle('اتجاه إجمالي المستحق خلال الفترة')
        self.chart_view.setChart(chart)
    def _open_compare_dialog(self):
        if len(self._current_rows) < 2:
            QMessageBox.information(self, 'مقارنة', 'يلزم وجود شهرين على الأقل لإجراء المقارنة.')
            return
        dlg = QDialog(self)
        dlg.setWindowTitle('مقارنة فترتين — Month vs Month')
        dlg.resize(1120, 760)
        dlg.setStyleSheet("""
            QDialog { background: #f4f8fc; color: #0f172a; }
            QLabel { color: #0f172a; background: transparent; }
            QFrame#card { background: #ffffff; border: 1px solid #dbe7f3; border-radius: 14px; }
            QComboBox, QPushButton { min-height: 34px; border-radius: 10px; padding: 6px 12px; }
            QComboBox { background: #ffffff; border: 1px solid #cbd5e1; }
            QPushButton { background: #2f80ed; color: white; border: 1px solid #2f80ed; font-weight: 700; }
            QPushButton:hover { background: #1d6fda; }
            QTableWidget { background: #ffffff; alternate-background-color: #f8fbff; color: #0f172a; gridline-color: #e2e8f0; }
            QHeaderView::section { background: #2f5aa6; color: white; padding: 8px; border: none; font-weight: 700; }
        """)
        lay = QVBoxLayout(dlg)
        filter_card = QFrame(); filter_card.setObjectName('card')
        filter_l = QHBoxLayout(filter_card); filter_l.setContentsMargins(12, 12, 12, 12)
        filter_l.addWidget(QLabel('الفترة A:'))
        cmb_a = QComboBox(); cmb_b = QComboBox()
        months = [m for m, _ in self._current_rows]
        for m in months:
            cmb_a.addItem(m)
            cmb_b.addItem(m)
        if len(months) >= 2:
            cmb_a.setCurrentText(months[-2])
            cmb_b.setCurrentText(months[-1])
        filter_l.addWidget(cmb_a)
        filter_l.addWidget(QLabel('الفترة B:'))
        filter_l.addWidget(cmb_b)
        btn_refresh = QPushButton('تحديث المقارنة')
        filter_l.addWidget(btn_refresh)
        filter_l.addStretch(1)
        lay.addWidget(filter_card)
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(10)
        cards = {}
        for key, title in [('a','الفترة A'),('b','الفترة B'),('d','الفرق'),('p','نسبة التغير'),('f','Forecast')]:
            card = self._make_kpi(title)
            cards[key] = card
            kpi_row.addWidget(card)
        lay.addLayout(kpi_row)
        mid = QHBoxLayout(); mid.setSpacing(10)
        chart_card = QFrame(); chart_card.setObjectName('card')
        chart_l = QVBoxLayout(chart_card); chart_l.setContentsMargins(12, 12, 12, 12)
        chart_l.addWidget(QLabel('مقارنة مرئية بين الفترتين على إجمالي المستحق'))
        chart_view = QChartView(); chart_view.setRenderHint(QPainter.Antialiasing); chart_view.setMinimumHeight(340)
        chart_l.addWidget(chart_view, 1)
        mid.addWidget(chart_card, 2)
        insights_card = QFrame(); insights_card.setObjectName('card')
        insights_l = QVBoxLayout(insights_card); insights_l.setContentsMargins(12, 12, 12, 12)
        insights_l.addWidget(QLabel('Compare Insights + Top Impact'))
        insights = QTextEdit(); insights.setReadOnly(True)
        insights.setStyleSheet('QTextEdit{background:#fffdf7;border:1px solid #f3e2b5;border-radius:12px;padding:10px;color:#92400e;}')
        insights_l.addWidget(insights, 1)
        mid.addWidget(insights_card, 1)
        lay.addLayout(mid, 1)
        tbl_card = QFrame(); tbl_card.setObjectName('card')
        tbl_l = QVBoxLayout(tbl_card); tbl_l.setContentsMargins(12, 12, 12, 12)
        tbl = QTableWidget(0, 5)
        tbl.setAlternatingRowColors(True)
        tbl.setHorizontalHeaderLabels(['الفرع', 'الفترة A', 'الفترة B', 'الفرق', 'النسبة'])
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            tbl.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        tbl_l.addWidget(tbl)
        lay.addWidget(tbl_card, 1)
        btns = QHBoxLayout()
        btn_close = QPushButton('إغلاق')
        btn_close.clicked.connect(dlg.accept)
        btns.addStretch(1); btns.addWidget(btn_close)
        lay.addLayout(btns)
        def _render_compare():
            month_a = cmb_a.currentText().strip()
            month_b = cmb_b.currentText().strip()
            if not month_a or not month_b:
                return
            a_val = next((float(v or 0.0) for m, v in self._current_rows if m == month_a), 0.0)
            b_val = next((float(v or 0.0) for m, v in self._current_rows if m == month_b), 0.0)
            delta = b_val - a_val
            pct = ((delta / a_val) * 100.0) if a_val else (100.0 if delta else 0.0)
            forecast = self._forecast_next_value([(month_a, a_val), (month_b, b_val)])
            cards['a']._value.setText(f"{month_a} — {_fmt_money(a_val)}")
            cards['b']._value.setText(f"{month_b} — {_fmt_money(b_val)}")
            cards['d']._value.setText(_fmt_money(delta))
            cards['p']._value.setText(f"{pct:.1f}%")
            cards['f']._value.setText(_fmt_money(forecast))
            chart = QChart(); chart.setBackgroundVisible(False); chart.legend().setVisible(True); chart.setTitle(f'مقارنة {month_a} مقابل {month_b}')
            series = QBarSeries()
            a_set = QBarSet(month_a); a_set.append(a_val); a_set.setColor(QColor('#60a5fa'))
            b_set = QBarSet(month_b); b_set.append(b_val); b_set.setColor(QColor('#34d399'))
            series.append(a_set); series.append(b_set)
            try:
                series.setLabelsVisible(True)
                series.setLabelsPosition(QAbstractBarSeries.LabelsOutsideEnd)
                series.setLabelsFormat('@value')
            except Exception:
                pass
            chart.addSeries(series)
            axis_x = QBarCategoryAxis(); axis_x.append(['إجمالي المستحق'])
            axis_y = QValueAxis(); axis_y.setLabelFormat('%0.0f'); axis_y.setRange(0, max(a_val, b_val, 1.0) * 1.30)
            chart.addAxis(axis_x, Qt.AlignBottom); chart.addAxis(axis_y, Qt.AlignLeft)
            series.attachAxis(axis_x); series.attachAxis(axis_y)
            chart_view.setChart(chart)
            prev_d = self._month_detail(month_a)
            cur_d = self._month_detail(month_b)
            prev_br = dict(prev_d.get('branches', []))
            cur_br = dict(cur_d.get('branches', []))
            all_br = sorted(set(prev_br) | set(cur_br), key=lambda x: abs(cur_br.get(x, 0.0) - prev_br.get(x, 0.0)), reverse=True)
            tbl.setRowCount(0)
            top_up = []
            top_down = []
            for br in all_br:
                prev_val = float(prev_br.get(br, 0.0))
                cur_val = float(cur_br.get(br, 0.0))
                diff = cur_val - prev_val
                ratio = ((diff / prev_val) * 100.0) if prev_val else (100.0 if diff else 0.0)
                row = tbl.rowCount(); tbl.insertRow(row)
                vals = [br, _fmt_money(prev_val), _fmt_money(cur_val), _fmt_money(diff), f'{ratio:.1f}%']
                for c, x in enumerate(vals):
                    it = QTableWidgetItem(str(x)); it.setTextAlignment(Qt.AlignCenter)
                    if c == 0:
                        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    tbl.setItem(row, c, it)
                if diff > 0:
                    row_color, fg = QColor('#ecfdf5'), QColor('#047857'); top_up.append((br, diff, prev_val, cur_val))
                elif diff < 0:
                    row_color, fg = QColor('#fff1f2'), QColor('#b42318'); top_down.append((br, diff, prev_val, cur_val))
                else:
                    row_color, fg = QColor('#f8fafc'), QColor('#334155')
                for c in range(tbl.columnCount()):
                    item = tbl.item(row, c)
                    if item:
                        item.setBackground(row_color)
                        item.setForeground(fg)
            impacts = self._top_impact_analysis(month_a, month_b, 5)
            impact_html = ''.join(
                f"• <b>{br}</b>: {_fmt_money(diff)} <span style='color:#64748b'>({_fmt_money(prev_v)} → {_fmt_money(cur_v)})</span><br>"
                for br, diff, prev_v, cur_v in impacts
            ) or '• لا يوجد تأثيرات كافية.<br>'
            compare_ai = self._compare_behavior_summary(month_a, a_val, month_b, b_val)
            insights.setHtml(
                f"<b>Month vs Month</b><br>"
                f"• الفترة A: <b>{month_a}</b> = <b>{_fmt_money(a_val)}</b><br>"
                f"• الفترة B: <b>{month_b}</b> = <b>{_fmt_money(b_val)}</b><br>"
                f"• الفرق: <b>{_fmt_money(delta)}</b> | نسبة التغير: <b>{pct:.1f}%</b><br>"
                f"• Forecast التالي بناءً على آخر فرق: <b>{_fmt_money(forecast)}</b><br>"
                f"• أعلى فرع صعودًا: <b>{top_up[0][0] if top_up else 'لا يوجد'}</b><br>"
                f"• أعلى فرع هبوطًا: <b>{top_down[0][0] if top_down else 'لا يوجد'}</b><br><br>"
                f"<b>AI-3 Compare Reading</b><br>"
                f"• التصنيف: <span style='color:{compare_ai['color']}'><b>{compare_ai['label']}</b></span><br>"
                f"• {compare_ai['text']}<br><br>"
                f"<b>Top Impact Analysis</b><br>{impact_html}"
            )
        btn_refresh.clicked.connect(_render_compare)
        _render_compare()
        dlg.exec()
    def _open_month_drilldown(self, month: str):
        month = (month or '').strip()
        if not month:
            return
        detail = self._month_detail(month)
        dlg = QDialog(self)
        dlg.setWindowTitle(f'Drilldown — {month}')
        dlg.resize(980, 620)
        dlg.setStyleSheet("""
            QDialog { background: #f4f8fc; color: #0f172a; }
            QLabel { color: #0f172a; background: transparent; }
            QTableWidget { background: #ffffff; alternate-background-color: #f8fbff; color: #0f172a; gridline-color: #e2e8f0; }
            QHeaderView::section { background: #2f5aa6; color: white; padding: 8px; border: none; font-weight: 700; }
            QPushButton { background: #2f80ed; color: white; border: 1px solid #2f80ed; border-radius: 10px; min-height: 34px; padding: 6px 14px; font-weight: 700; }
            QPushButton:hover { background: #1d6fda; }
        """)
        lay = QVBoxLayout(dlg)
        anomaly = self._detect_anomalies(self._current_rows).get('by_month', {}).get(month)
        ai3_profile = self._behavior_intelligence(self._current_rows)
        extra = ''
        if anomaly:
            extra = f" — <span style='color:#b42318'>AI-{anomaly.get('level','مراقبة')}</span> ({' | '.join(anomaly.get('reasons', [])[:2])})"
        extra += f" — <span style='color:{ai3_profile.get('color','#64748b')}'><b>{ai3_profile.get('label','-')}</b></span>"
        cap = QLabel(f'<b>تفصيل شهر {month}</b>{extra} — أعلى الفروع والموظفين')
        cap.setStyleSheet('font-size:12pt;color:#0f172a;')
        lay.addWidget(cap)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        summary = detail.get('summary', {}) or {}
        summary_lbl = QLabel(
            f"<b>إجمالي المرتبات الأساسية:</b> {_fmt_money(summary.get('gross_basic_total', 0.0))}"
            f" &nbsp;&nbsp; | &nbsp;&nbsp; <b>إجمالي المستحق:</b> {_fmt_money(summary.get('total_due_total', 0.0))}"
            f" &nbsp;&nbsp; | &nbsp;&nbsp; <b>المرتبات الفعلية الخارجة:</b> {_fmt_money(summary.get('actual_paid_out_total', 0.0))}"
        )
        summary_lbl.setStyleSheet('background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:8px 12px;color:#1e3a8a;font-weight:700;')
        lay.addWidget(summary_lbl)
        br_page = QWidget(); br_l = QVBoxLayout(br_page)
        br_tbl = QTableWidget(0, 3)
        br_tbl.setAlternatingRowColors(True)
        br_tbl.setHorizontalHeaderLabels(['الفرع', 'إجمالي المستحق', '%'])
        br_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 3):
            br_tbl.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        total = sum(v for _, v in detail.get('branches', []))
        for br, val in detail.get('branches', [])[:20]:
            row = br_tbl.rowCount(); br_tbl.insertRow(row)
            vals = [br, _fmt_money(val), _fmt_pct(val, total)]
            for c, x in enumerate(vals):
                it = QTableWidgetItem(str(x)); it.setTextAlignment(Qt.AlignCenter)
                if c == 0: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                br_tbl.setItem(row, c, it)
        br_l.addWidget(br_tbl)
        tabs.addTab(br_page, 'الفروع')
        comp_page = QWidget(); comp_l = QVBoxLayout(comp_page)
        comp_tbl = QTableWidget(0, 7)
        comp_tbl.setAlternatingRowColors(True)
        comp_tbl.setHorizontalHeaderLabels(['المرتب الأساسي', 'إجمالي المستحق', 'السلف اليومية', 'سلف يوم 20', 'التطبيقات', 'الزمالة', 'التأمينات'])
        for c in range(comp_tbl.columnCount()):
            comp_tbl.horizontalHeader().setSectionResizeMode(c, QHeaderView.Stretch)
        comp_totals = [
            summary.get('gross_basic_total', 0.0),
            summary.get('total_due_total', 0.0),
            summary.get('adv_daily_total', 0.0),
            summary.get('adv_day20_total', 0.0),
            summary.get('app_amount_total', 0.0),
            summary.get('fellowship_total', 0.0),
            summary.get('insurance_total', 0.0),
        ]
        comp_tbl.setRowCount(1)
        for c, val in enumerate(comp_totals):
            it = QTableWidgetItem(_fmt_money(val)); it.setTextAlignment(Qt.AlignCenter)
            f = it.font(); f.setBold(True); it.setFont(f)
            comp_tbl.setItem(0, c, it)
        comp_l.addWidget(comp_tbl)
        note = QLabel(f"العمولة تُعرض منفصلة ولا تدخل في رقم التحليل الأساسي. إجمالي العمولة لهذا الشهر: <b>{_fmt_money(summary.get('commission_total', 0.0))}</b>")
        note.setStyleSheet('color:#92400e;background:#fff7ed;border:1px solid #fed7aa;border-radius:10px;padding:8px 10px;')
        comp_l.addWidget(note)
        tabs.addTab(comp_page, 'ملخص المكونات')
        emp_page = QWidget(); emp_l = QVBoxLayout(emp_page)
        emp_tbl = QTableWidget(0, 11)
        emp_tbl.setAlternatingRowColors(True)
        emp_tbl.setHorizontalHeaderLabels(['الكود', 'الاسم / الفرع', 'المرتب الأساسي', 'إجمالي المستحق', 'السلف اليومية', 'سلف يوم 20', 'التطبيقات', 'الزمالة', 'التأمينات', 'العمولة', 'الفعلي الخارج'])
        emp_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        emp_tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c in range(2, emp_tbl.columnCount()):
            emp_tbl.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for row_data in detail.get('employee_rows', [])[:50]:
            row = emp_tbl.rowCount(); emp_tbl.insertRow(row)
            vals = [
                row_data.get('code') or '-',
                f"{row_data.get('name','-')} — {row_data.get('branch','-')}",
                _fmt_money(row_data.get('basic_salary', 0.0)),
                _fmt_money(row_data.get('total_due', 0.0)),
                _fmt_money(row_data.get('adv_daily', 0.0)),
                _fmt_money(row_data.get('adv_day20', 0.0)),
                _fmt_money(row_data.get('app_amount', 0.0)),
                _fmt_money(row_data.get('fellowship', 0.0)),
                _fmt_money(row_data.get('insurance_deduction', 0.0)),
                _fmt_money(row_data.get('commission', 0.0)),
                _fmt_money(row_data.get('actual_paid_out', 0.0)),
            ]
            for c, x in enumerate(vals):
                it = QTableWidgetItem(str(x)); it.setTextAlignment(Qt.AlignCenter)
                if c == 1: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                emp_tbl.setItem(row, c, it)
        emp_l.addWidget(emp_tbl)
        tabs.addTab(emp_page, 'تفصيل الموظفين')
        btns = QHBoxLayout()
        b = QPushButton('إغلاق'); b.clicked.connect(dlg.accept)
        btns.addStretch(1); btns.addWidget(b)
        lay.addLayout(btns)
        dlg.exec()
    def _open_ai_analytics(self):
        try:
            dlg = PayrollAIAnalyticsDialog(self, parent=self)
            dlg.exec()
        except Exception as e:
            QMessageBox.warning(self, 'تحليلات AI', f'تعذر فتح تحليلات AI.\n{e}')
    def export_excel(self):
        path, _ = QFileDialog.getSaveFileName(self, 'حفظ Excel', 'payroll_trend.xlsx', 'Excel Files (*.xlsx)')
        if not path: return
        if not path.lower().endswith('.xlsx'): path += '.xlsx'
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Payroll Trend'
        ws.append(['الشهر','إجمالي المستحق'])
        for m, val in self._current_rows: ws.append([m, float(val or 0.0)])
        wb.save(path)
        QMessageBox.information(self, 'Excel', 'تم حفظ الملف\n' + path)
    def export_pdf(self, widget):
        path, _ = QFileDialog.getSaveFileName(self, 'حفظ PDF', 'payroll_trend.pdf', 'PDF Files (*.pdf)')
        if not path:
            return
        if not path.lower().endswith('.pdf'):
            path += '.pdf'
        pdf = QPdfWriter(path)
        pdf.setPageSize(QPageSize(QPageSize.A4))
        pdf.setPageOrientation(QPageLayout.Orientation.Landscape if self.width() >= self.height() else QPageLayout.Orientation.Portrait)
        pdf.setPageMargins(QMarginsF(10, 10, 10, 10))
        pdf.setResolution(160)
        painter = QPainter(pdf)
        page_rect = pdf.pageLayout().paintRectPixels(pdf.resolution())
        header_h = int(page_rect.height() * 0.14)
        header_rect = QRect(0, 0, page_rect.width(), header_h)
        painter.fillRect(header_rect, QColor('#2f5aa6'))
        painter.setPen(Qt.white)
        title_font = QFont(); title_font.setPointSize(16); title_font.setBold(True)
        painter.setFont(title_font)
        painter.drawText(header_rect.adjusted(20, 12, -20, -header_h // 2), Qt.AlignRight | Qt.AlignVCenter, 'تحليل اتجاه المرتبات')
        sub_font = QFont(); sub_font.setPointSize(9)
        painter.setFont(sub_font)
        painter.drawText(header_rect.adjusted(20, header_h // 2 - 8, -20, -12), Qt.AlignRight | Qt.AlignVCenter, self.lbl_sub.text())
        body_top = header_h + 16
        body_rect = QRect(0, body_top, page_rect.width(), page_rect.height() - body_top)
        pix = widget.grab()
        scaled = pix.scaled(body_rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = body_rect.x() + (body_rect.width() - scaled.width()) // 2
        y = body_rect.y() + (body_rect.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
        painter.end()
        QMessageBox.information(self, 'PDF', 'تم حفظ الملف\n' + path)
    def _toggle_maximize(self):
        if self._maximized:
            self.showNormal(); self.btn_max.setText('□')
        else:
            self.showMaximized(); self.btn_max.setText('❐')
        self._maximized = not self._maximized
    def resizeEvent(self, event):
        super().resizeEvent(event)
        for view in self.chart_views:
            view.setMinimumHeight(max(320, int(self.height() * 0.42)))


class PayrollAIAnalyticsDialog(QDialog):
    def __init__(self, trend_dialog: PayrollTrendDialog, parent=None):
        super().__init__(parent or trend_dialog)
        self.trend = trend_dialog
        self.setWindowTitle('تحليلات AI')
        self.resize(1180, 760)
        self._build()
        self._load_filters()
        self.refresh()
    def _build(self):
        self.setStyleSheet("""
            QDialog{background:#eef4fb;color:#0f172a;}
            QLabel{color:#0f172a;background:transparent;}
            QFrame#card{background:#ffffff;border:1px solid #dbe7f3;border-radius:14px;}
            QComboBox,QPushButton{min-height:34px;padding:6px 12px;border-radius:10px;}
            QComboBox{background:#ffffff;border:1px solid #cbd5e1;}
            QPushButton{background:#ffffff;border:1px solid #cbd5e1;font-weight:700;}
            QPushButton#primary{background:#0f766e;color:white;border-color:#0f766e;}
            QTableWidget{background:#ffffff;alternate-background-color:#f8fbff;color:#0f172a;gridline-color:#e2e8f0;}
            QHeaderView::section{background:#2f5aa6;color:white;padding:8px;border:none;font-weight:700;}
            QTextEdit{background:#fffaf0;border:1px solid #f4d8a8;border-radius:12px;padding:10px;color:#7c2d12;font-size:11pt;}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        header = QFrame(); header.setObjectName('card')
        hl = QVBoxLayout(header); hl.setContentsMargins(14, 14, 14, 14); hl.setSpacing(10)
        title = QLabel('تحليلات AI')
        f = QFont(); f.setPointSize(15); f.setBold(True); title.setFont(f)
        self.lbl_hint = QLabel('قراءة تنفيذية منفصلة مع فلاتر ورسومات مبنية على نفس محرك Payroll Trend.')
        hl.addWidget(title)
        hl.addWidget(self.lbl_hint)
        filters = QHBoxLayout(); filters.setSpacing(8)
        self.cmb_from = QComboBox(); self.cmb_from.setMinimumWidth(130)
        self.cmb_to = QComboBox(); self.cmb_to.setMinimumWidth(130)
        self.cmb_analysis = QComboBox(); self.cmb_analysis.addItems(['الكل', 'شذوذ', 'سلوك', 'تكاليف'])
        self.cmb_analysis.setMinimumWidth(130)
        self.lbl_branch = QLabel('نطاق الفروع: ' + self.trend.btn_branches.text())
        self.lbl_category = QLabel('الفئة: ' + self.trend.cmb_category.currentText())
        self.btn_refresh = QPushButton('تحديث'); self.btn_refresh.setObjectName('primary')
        self.btn_close = QPushButton('إغلاق')
        filters.addWidget(QLabel('من شهر:'))
        filters.addWidget(self.cmb_from)
        filters.addWidget(QLabel('إلى شهر:'))
        filters.addWidget(self.cmb_to)
        filters.addWidget(QLabel('نوع التحليل:'))
        filters.addWidget(self.cmb_analysis)
        filters.addWidget(self.lbl_category)
        filters.addWidget(self.lbl_branch)
        filters.addStretch(1)
        filters.addWidget(self.btn_refresh)
        filters.addWidget(self.btn_close)
        hl.addLayout(filters)
        root.addWidget(header)
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(10)
        self.kpi_alerts = self._make_kpi('عدد التنبيهات')
        self.kpi_behavior = self._make_kpi('السلوك العام')
        self.kpi_high = self._make_kpi('أعلى شهر')
        self.kpi_low = self._make_kpi('أقل شهر')
        for card in [self.kpi_alerts, self.kpi_behavior, self.kpi_high, self.kpi_low]:
            kpi_row.addWidget(card)
        root.addLayout(kpi_row)
        body = QHBoxLayout(); body.setSpacing(10)
        left = QVBoxLayout(); left.setSpacing(10)
        chart_card = QFrame(); chart_card.setObjectName('card')
        cl = QVBoxLayout(chart_card); cl.setContentsMargins(12, 12, 12, 12)
        cl.addWidget(QLabel('Trend AI'))
        self.chart_trend = QChartView(); self.chart_trend.setRenderHint(QPainter.Antialiasing); self.chart_trend.setMinimumHeight(320)
        cl.addWidget(self.chart_trend)
        left.addWidget(chart_card, 2)
        bar_card = QFrame(); bar_card.setObjectName('card')
        bl = QVBoxLayout(bar_card); bl.setContentsMargins(12, 12, 12, 12)
        bl.addWidget(QLabel('قراءة المقارنة داخل الفترة'))
        self.chart_bar = QChartView(); self.chart_bar.setRenderHint(QPainter.Antialiasing); self.chart_bar.setMinimumHeight(240)
        bl.addWidget(self.chart_bar)
        left.addWidget(bar_card, 1)
        right = QVBoxLayout(); right.setSpacing(10)
        insight_card = QFrame(); insight_card.setObjectName('card')
        il = QVBoxLayout(insight_card); il.setContentsMargins(12, 12, 12, 12)
        il.addWidget(QLabel('AI Executive Reading'))
        self.txt_insights = QTextEdit(); self.txt_insights.setReadOnly(True)
        il.addWidget(self.txt_insights)
        right.addWidget(insight_card, 1)
        tbl_card = QFrame(); tbl_card.setObjectName('card')
        tl = QVBoxLayout(tbl_card); tl.setContentsMargins(12, 12, 12, 12)
        tl.addWidget(QLabel('Anomalies Table'))
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(['الشهر', 'القيمة', 'المستوى', 'الملاحظات'])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tl.addWidget(self.tbl)
        right.addWidget(tbl_card, 1)
        body.addLayout(left, 3)
        body.addLayout(right, 2)
        root.addLayout(body, 1)
        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_close.clicked.connect(self.accept)
        self.cmb_analysis.currentIndexChanged.connect(self.refresh)
    def _make_kpi(self, title: str):
        card = QFrame(); card.setObjectName('card')
        lay = QVBoxLayout(card); lay.setContentsMargins(14, 10, 14, 10)
        val = QLabel('-')
        f = QFont(); f.setPointSize(14); f.setBold(True); val.setFont(f)
        ttl = QLabel(title); ttl.setStyleSheet('color:#64748b;')
        lay.addWidget(val)
        lay.addWidget(ttl)
        card._value = val
        return card
    def _load_filters(self):
        months = [str(m) for m, _v in (self.trend._current_rows or [])]
        self.cmb_from.clear(); self.cmb_to.clear()
        for m in months:
            self.cmb_from.addItem(m)
            self.cmb_to.addItem(m)
        if months:
            self.cmb_from.setCurrentText(months[0])
            self.cmb_to.setCurrentText(months[-1])
    def refresh(self):
        rows = self.trend._filtered_rows_between(self.cmb_from.currentText().strip(), self.cmb_to.currentText().strip())
        if not rows:
            self.kpi_alerts._value.setText('0')
            self.kpi_behavior._value.setText('غير كاف')
            self.kpi_high._value.setText('-')
            self.kpi_low._value.setText('-')
            self.txt_insights.setHtml('<b>لا توجد بيانات ضمن الفلاتر الحالية.</b>')
            self.tbl.setRowCount(0)
            self.chart_trend.setChart(QChart())
            self.chart_bar.setChart(QChart())
            return
        anomalies = self.trend._detect_anomalies(rows)
        behavior = self.trend._behavior_intelligence(rows)
        suggestions = self.trend._generate_cost_suggestions(rows)
        top = max(rows, key=lambda x: float(x[1] or 0.0))
        low = min(rows, key=lambda x: float(x[1] or 0.0))
        self.kpi_alerts._value.setText(str(anomalies.get('count', 0)))
        self.kpi_behavior._value.setText(str(behavior.get('label', '-')))
        self.kpi_high._value.setText(f'{top[0]} — {_fmt_money(top[1])}')
        self.kpi_low._value.setText(f'{low[0]} — {_fmt_money(low[1])}')
        self._fill_table(rows, anomalies)
        self._build_trend_chart(rows)
        self._build_bar_chart(rows)
        mode = self.cmb_analysis.currentText().strip()
        parts = ['<b>ملخص تنفيذي</b><br>']
        parts.append(f"• السلوك العام: <b>{behavior.get('label', '-')}</b> — {behavior.get('summary', '')}<br>")
        parts.append(f"• عدد التنبيهات داخل الفترة: <b>{anomalies.get('count', 0)}</b><br>")
        if mode in ('الكل', 'شذوذ'):
            parts.append('<br><b>أقوى الشذوذات</b><br>')
            if anomalies.get('top'):
                for month, info in anomalies.get('top', [])[:3]:
                    parts.append(f"• <b>{month}</b>: {', '.join(info.get('reasons', [])[:2])}<br>")
            else:
                parts.append('• لا توجد شذوذات قوية داخل المدى المختار.<br>')
        if mode in ('الكل', 'سلوك'):
            parts.append('<br><b>Behavior Details</b><br>')
            for line in (behavior.get('details') or [])[:4]:
                parts.append(f'• {line}<br>')
        if mode in ('الكل', 'تكاليف'):
            parts.append('<br><b>Cost Reduction Suggestions</b><br>')
            if suggestions:
                parts.extend(suggestions[:4])
            else:
                parts.append('• لا توجد توصيات قوية لتقليل التكلفة في الفترة الحالية.<br>')
        self.txt_insights.setHtml(''.join(parts))
    def _fill_table(self, rows, anomalies):
        tops = anomalies.get('top', [])
        months_map = {str(m): float(v or 0.0) for m, v in rows}
        data = [(m, months_map.get(str(m), 0.0), info.get('level', ''), ' | '.join(info.get('reasons', []))) for m, info in tops]
        self.tbl.setRowCount(len(data))
        for r, (m, v, lvl, reason) in enumerate(data):
            vals = [m, _fmt_money(v), lvl, reason]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setTextAlignment(Qt.AlignCenter if c < 3 else (Qt.AlignRight | Qt.AlignVCenter))
                if lvl == 'مرتفع':
                    it.setBackground(QColor('#fee2e2'))
                elif lvl == 'متوسط':
                    it.setBackground(QColor('#fef3c7'))
                elif lvl:
                    it.setBackground(QColor('#e0f2fe'))
                self.tbl.setItem(r, c, it)
        if not data and self.cmb_analysis.currentText().strip() in ('الكل', 'شذوذ'):
            self.tbl.setRowCount(1)
            placeholders = ['لا يوجد', '-', '-', 'لا توجد شذوذات قوية']
            for c, val in enumerate(placeholders):
                it = QTableWidgetItem(val)
                it.setTextAlignment(Qt.AlignCenter)
                self.tbl.setItem(0, c, it)
    def _build_trend_chart(self, rows):
        chart = QChart(); chart.legend().hide(); chart.setBackgroundBrush(QBrush(QColor('#ffffff')))
        series = QLineSeries()
        months = []
        vals = [float(v or 0.0) for _m, v in rows]
        for i, (m, v) in enumerate(rows):
            series.append(i, float(v or 0.0))
            months.append(str(m))
        try:
            series.setPointsVisible(True)
            series.setPointLabelsVisible(True)
            series.setPointLabelsFormat('@yPoint')
        except Exception:
            pass
        chart.addSeries(series)
        axis_x = QBarCategoryAxis(); axis_x.append(months)
        axis_y = QValueAxis(); max_val = max(vals) if vals else 0.0
        axis_y.setRange(0, max_val * 1.2 if max_val > 0 else 100)
        chart.addAxis(axis_x, Qt.AlignBottom); chart.addAxis(axis_y, Qt.AlignLeft)
        series.attachAxis(axis_x); series.attachAxis(axis_y)
        chart.setTitle('Trend AI داخل الفترة المختارة')
        self.chart_trend.setChart(chart)
    def _build_bar_chart(self, rows):
        chart = QChart(); chart.legend().hide(); chart.setBackgroundBrush(QBrush(QColor('#ffffff')))
        if len(rows) >= 2:
            labels = [str(rows[0][0]), str(rows[-1][0])]
            vals = [float(rows[0][1] or 0.0), float(rows[-1][1] or 0.0)]
        else:
            labels = [str(rows[0][0])] if rows else ['-']
            vals = [float(rows[0][1] or 0.0)] if rows else [0.0]
        bset = QBarSet('Payroll')
        for v in vals:
            bset.append(float(v or 0.0))
        series = QBarSeries(); series.append(bset)
        chart.addSeries(series)
        axis_x = QBarCategoryAxis(); axis_x.append(labels)
        axis_y = QValueAxis(); max_val = max(vals) if vals else 0.0
        axis_y.setRange(0, max_val * 1.2 if max_val > 0 else 100)
        chart.addAxis(axis_x, Qt.AlignBottom); chart.addAxis(axis_y, Qt.AlignLeft)
        series.attachAxis(axis_x); series.attachAxis(axis_y)
        chart.setTitle('بداية vs نهاية الفترة')
        self.chart_bar.setChart(chart)
