
from __future__ import annotations
from datetime import date, datetime, timedelta
import sqlite3
import re
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
)
from PySide6.QtCore import Qt

def _connect(db_path: str):
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    return con

def _msg(parent, title, text, icon=QMessageBox.Information):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.Ok)
    box.setStyleSheet("QMessageBox, QDialog{background:#fff;color:#111827;} QLabel{color:#111827;} QPushButton{min-width:90px;padding:6px 12px;}")
    box.exec()

def _month_list(n=24):
    y=date.today().year; m=date.today().month
    out=[]
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m-=1
        if m==0: m=12; y-=1
    return out

def _month_range(month: str):
    y=int(month[:4]); m=int(month[5:7])
    start=date(y,m,1)
    if m==12: end=date(y+1,1,1)
    else: end=date(y,m+1,1)
    return start, end

class HRKPIDialog(QDialog):
    """
    Dashboard مؤشرات HR (على نهج ISO) - مؤشرات إدارية:
    - Headcount
    - Hires / Resignations
    - Turnover %
    - Absence rate + Late avg (إذا attendance موجود)
    - Training completions + Expiring certs
    - Avg performance score
    """
    def __init__(self, db_path: str, apply_light_theme=None, parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.setWindowTitle("مؤشرات الموارد البشرية (HR KPI)")
        self.resize(1100, 720)
        if apply_light_theme:
            apply_light_theme(self)

        root=QVBoxLayout(self)
        top=QHBoxLayout(); root.addLayout(top)

        self.month_combo=QComboBox()
        for m in _month_list(24): self.month_combo.addItem(m)

        self.branch_filter=QComboBox(); self.branch_filter.addItem("كل الفروع")
        calc=QPushButton("حساب المؤشرات")
        calc.clicked.connect(self.refresh)

        top_fm=QFormLayout()
        top_fm.addRow("الشهر", self.month_combo)
        top_fm.addRow("فلتر الفرع", self.branch_filter)
        top.addLayout(top_fm)
        top.addWidget(calc)
        top.addStretch(1)

        self.kpi_table=QTableWidget(0, 2)
        self.kpi_table.setHorizontalHeaderLabels(["المؤشر", "القيمة"])
        self.kpi_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.kpi_table.verticalHeader().setVisible(False)
        root.addWidget(self.kpi_table)

        self.branch_table=QTableWidget(0, 7)
        self.branch_table.setHorizontalHeaderLabels([
            "الفرع","عدد الموظفين","التعيينات","الاستقالات","غياب (يوم)","تدريبات مكتملة","متوسط التقييم"
        ])
        self.branch_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.branch_table.verticalHeader().setVisible(False)
        root.addWidget(self.branch_table)

        self.month_combo.currentIndexChanged.connect(self.refresh)
        self.branch_filter.currentIndexChanged.connect(self.refresh)

        self.refresh_branches()
        self.refresh()

    def refresh_branches(self):
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            cur.execute("SELECT DISTINCT branch FROM employees ORDER BY branch")
            branches=[r[0] for r in cur.fetchall() if r[0]]
        finally:
            con.close()
        curtxt=self.branch_filter.currentText()
        self.branch_filter.blockSignals(True)
        self.branch_filter.clear()
        self.branch_filter.addItem("كل الفروع")
        for b in branches: self.branch_filter.addItem(b)
        idx=self.branch_filter.findText(curtxt)
        self.branch_filter.setCurrentIndex(idx if idx>=0 else 0)
        self.branch_filter.blockSignals(False)

    def refresh(self):
        month=self.month_combo.currentText().strip()
        branch=self.branch_filter.currentText().strip()
        start,end=_month_range(month)

        con=_connect(self.db_path)
        try:
            cur=con.cursor()

            # headcount end (active now in branch)
            if branch!="كل الفروع":
                cur.execute("SELECT COUNT(*) FROM employees WHERE is_active=1 AND branch=?", (branch,))
            else:
                cur.execute("SELECT COUNT(*) FROM employees WHERE is_active=1")
            headcount_end=cur.fetchone()[0]

            # headcount start approximation: active employees excluding those who became active in this month? we use hire_date
            if branch!="كل الفروع":
                cur.execute("SELECT COUNT(*) FROM employees WHERE (hire_date IS NULL OR date(hire_date) < ?) AND branch=?",
                            (start.isoformat(), branch))
            else:
                cur.execute("SELECT COUNT(*) FROM employees WHERE (hire_date IS NULL OR date(hire_date) < ?)",
                            (start.isoformat(),))
            headcount_start=cur.fetchone()[0]

            # hires within month (hire_date)
            if branch!="كل الفروع":
                cur.execute("SELECT COUNT(*) FROM employees WHERE hire_date IS NOT NULL AND date(hire_date) >= ? AND date(hire_date) < ? AND branch=?",
                            (start.isoformat(), end.isoformat(), branch))
            else:
                cur.execute("SELECT COUNT(*) FROM employees WHERE hire_date IS NOT NULL AND date(hire_date) >= ? AND date(hire_date) < ?",
                            (start.isoformat(), end.isoformat()))
            hires=cur.fetchone()[0]

            # resignations in month from status history (new_is_active=0)
            if branch!="كل الفروع":
                cur.execute(
                    "SELECT COUNT(*) FROM employee_status_history h JOIN employees e ON e.id=h.employee_id "
                    "WHERE h.new_is_active=0 AND datetime(h.changed_at) >= datetime(?) AND datetime(h.changed_at) < datetime(?) AND e.branch=?",
                    (start.isoformat(), end.isoformat(), branch)
                )
            else:
                cur.execute(
                    "SELECT COUNT(*) FROM employee_status_history h "
                    "WHERE h.new_is_active=0 AND datetime(h.changed_at) >= datetime(?) AND datetime(h.changed_at) < datetime(?)",
                    (start.isoformat(), end.isoformat())
                )
            resignations=cur.fetchone()[0]

            avg_headcount = (headcount_start + headcount_end) / 2 if (headcount_start+headcount_end)>0 else 0
            turnover = (resignations / avg_headcount * 100) if avg_headcount else 0.0

            # attendance: absent days, late avg
            absent_days = 0
            avg_late = 0.0
            try:
                if branch!="كل الفروع":
                    cur.execute(
                        "SELECT COALESCE(SUM(CASE WHEN a.absent=1 THEN 1 ELSE 0 END),0), "
                        "COALESCE(AVG(a.late_minutes),0) "
                        "FROM attendance a JOIN employees e ON e.id=a.employee_id "
                        "WHERE date(a.day) >= ? AND date(a.day) < ? AND e.branch=?",
                        (start.isoformat(), end.isoformat(), branch)
                    )
                else:
                    cur.execute(
                        "SELECT COALESCE(SUM(CASE WHEN absent=1 THEN 1 ELSE 0 END),0), COALESCE(AVG(late_minutes),0) "
                        "FROM attendance WHERE date(day) >= ? AND date(day) < ?",
                        (start.isoformat(), end.isoformat())
                    )
                absent_days, avg_late = cur.fetchone()
            except Exception:
                absent_days, avg_late = 0, 0.0

            # training completions in month
            if branch!="كل الفروع":
                cur.execute("SELECT COUNT(*) FROM employee_training WHERE date(completed_date) >= ? AND date(completed_date) < ? AND branch=?",
                            (start.isoformat(), end.isoformat(), branch))
            else:
                cur.execute("SELECT COUNT(*) FROM employee_training WHERE date(completed_date) >= ? AND date(completed_date) < ?",
                            (start.isoformat(), end.isoformat()))
            trainings=cur.fetchone()[0]

            # expiring certifications next 30 days
            if branch!="كل الفروع":
                cur.execute("SELECT COUNT(*) FROM employee_training WHERE date(expiry_date) <= date('now','+30 day') AND branch=?",
                            (branch,))
            else:
                cur.execute("SELECT COUNT(*) FROM employee_training WHERE date(expiry_date) <= date('now','+30 day')")
            expiring=cur.fetchone()[0]

            # avg evaluation score for month
            if branch!="كل الفروع":
                cur.execute("SELECT COALESCE(AVG(total),0) FROM employee_evaluations WHERE month=? AND branch=?", (month, branch))
            else:
                cur.execute("SELECT COALESCE(AVG(total),0) FROM employee_evaluations WHERE month=?", (month,))
            avg_score=cur.fetchone()[0] or 0

        finally:
            con.close()

        self._fill_kpis(month, headcount_start, headcount_end, hires, resignations, turnover, absent_days, avg_late, trainings, expiring, avg_score)
        self._fill_branch_table(month, start, end)

    def _fill_kpis(self, month, head_start, head_end, hires, resign, turnover, absent_days, avg_late, trainings, expiring, avg_score):
        rows=[
            ("الشهر", month),
            ("عدد الموظفين (بداية الشهر)", head_start),
            ("عدد الموظفين (نهاية الشهر)", head_end),
            ("التعيينات خلال الشهر", hires),
            ("الاستقالات خلال الشهر", resign),
            ("معدل الدوران Turnover %", f"{turnover:.1f}%"),
            ("إجمالي أيام الغياب (مسجلة)", absent_days),
            ("متوسط التأخير (دقيقة)", f"{avg_late:.1f}"),
            ("تدريبات مكتملة خلال الشهر", trainings),
            ("اعتمادات تنتهي خلال 30 يوم", expiring),
            ("متوسط تقييم الأداء (100)", f"{avg_score:.1f}")
        ]
        self.kpi_table.setRowCount(0)
        for k,v in rows:
            r=self.kpi_table.rowCount()
            self.kpi_table.insertRow(r)
            it1=QTableWidgetItem(str(k)); it1.setFlags(it1.flags() ^ Qt.ItemIsEditable)
            it2=QTableWidgetItem(str(v)); it2.setFlags(it2.flags() ^ Qt.ItemIsEditable)
            self.kpi_table.setItem(r,0,it1); self.kpi_table.setItem(r,1,it2)

    def _fill_branch_table(self, month, start, end):
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            cur.execute("SELECT DISTINCT branch FROM employees ORDER BY branch")
            branches=[r[0] for r in cur.fetchall() if r[0]]
            out=[]
            for br in branches:
                cur.execute("SELECT COUNT(*) FROM employees WHERE is_active=1 AND branch=?", (br,))
                head=cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM employees WHERE hire_date IS NOT NULL AND date(hire_date) >= ? AND date(hire_date) < ? AND branch=?",
                            (start.isoformat(), end.isoformat(), br))
                hires=cur.fetchone()[0]
                cur.execute(
                    "SELECT COUNT(*) FROM employee_status_history h JOIN employees e ON e.id=h.employee_id "
                    "WHERE h.new_is_active=0 AND datetime(h.changed_at) >= datetime(?) AND datetime(h.changed_at) < datetime(?) AND e.branch=?",
                    (start.isoformat(), end.isoformat(), br)
                )
                resign=cur.fetchone()[0]
                # absent
                try:
                    cur.execute(
                        "SELECT COALESCE(SUM(CASE WHEN a.absent=1 THEN 1 ELSE 0 END),0) "
                        "FROM attendance a JOIN employees e ON e.id=a.employee_id "
                        "WHERE date(a.day) >= ? AND date(a.day) < ? AND e.branch=?",
                        (start.isoformat(), end.isoformat(), br)
                    )
                    absent=cur.fetchone()[0]
                except Exception:
                    absent=0
                cur.execute("SELECT COUNT(*) FROM employee_training WHERE date(completed_date) >= ? AND date(completed_date) < ? AND branch=?",
                            (start.isoformat(), end.isoformat(), br))
                trainings=cur.fetchone()[0]
                cur.execute("SELECT COALESCE(AVG(total),0) FROM employee_evaluations WHERE month=? AND branch=?", (month, br))
                avg_score=cur.fetchone()[0] or 0
                out.append((br, head, hires, resign, absent, trainings, f"{avg_score:.1f}"))
        finally:
            con.close()

        self.branch_table.setRowCount(0)
        for rdata in out:
            r=self.branch_table.rowCount()
            self.branch_table.insertRow(r)
            for c,val in enumerate(rdata):
                it=QTableWidgetItem(str(val))
                it.setFlags(it.flags() ^ Qt.ItemIsEditable)
                self.branch_table.setItem(r,c,it)
