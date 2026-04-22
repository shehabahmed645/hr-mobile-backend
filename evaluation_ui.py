
from __future__ import annotations
from datetime import date
import sqlite3
import re
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPushButton,
    QComboBox, QSpinBox, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView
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
    # current month + previous n-1 months
    y = date.today().year
    m = date.today().month
    out=[]
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return out

class PerformanceDialog(QDialog):
    """تقييم أداء مناسب للضيافة (100 نقطة)"""
    def __init__(self, db_path: str, apply_light_theme=None, parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.setWindowTitle("تقييم الأداء")
        self.resize(1220, 720)
        if apply_light_theme:
            apply_light_theme(self)

        root=QVBoxLayout(self)

        top=QHBoxLayout()
        root.addLayout(top)

        self.month_combo=QComboBox()
        for m in _month_list(24):
            self.month_combo.addItem(m)
        self.branch_filter=QComboBox()
        self.branch_filter.addItem("كل الفروع")
        self.emp_combo=QComboBox()

        self.service=QSpinBox(); self.service.setRange(0,25); self.service.setValue(20)
        self.hygiene=QSpinBox(); self.hygiene.setRange(0,25); self.hygiene.setValue(20)
        self.teamwork=QSpinBox(); self.teamwork.setRange(0,20); self.teamwork.setValue(15)
        self.punctual=QSpinBox(); self.punctual.setRange(0,15); self.punctual.setValue(10)
        self.supervisor=QSpinBox(); self.supervisor.setRange(0,15); self.supervisor.setValue(10)

        self.note=QLineEdit()

        save=QPushButton("حفظ التقييم")
        save.clicked.connect(self.save_eval)
        top10=QPushButton("أعلى 10 موظفين")
        top10.clicked.connect(self.show_top10)
        refresh=QPushButton("تحديث")
        refresh.clicked.connect(self.refresh_all)

        fm=QFormLayout()
        fm.addRow("الشهر", self.month_combo)
        fm.addRow("فلتر الفرع", self.branch_filter)
        fm.addRow("الموظف", self.emp_combo)
        fm.addRow("جودة الخدمة (25)", self.service)
        fm.addRow("النظافة/السلامة (25)", self.hygiene)
        fm.addRow("العمل الجماعي (20)", self.teamwork)
        fm.addRow("الالتزام بالمواعيد (15)", self.punctual)
        fm.addRow("تقييم المشرف (15)", self.supervisor)
        fm.addRow("ملاحظة", self.note)

        top.addLayout(fm)
        top.addWidget(save)
        top.addWidget(top10)
        top.addWidget(refresh)
        top.addStretch(1)

        self.table=QTableWidget(0, 11)
        self.table.setHorizontalHeaderLabels([
            "ID","الشهر","الفرع","كود","اسم الموظف","الخدمة","النظافة","الفريق","الالتزام","المشرف","الإجمالي/100"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setColumnHidden(0, True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.table)

        bottom=QHBoxLayout()
        root.addLayout(bottom)
        delbtn=QPushButton("حذف التقييم المحدد")
        delbtn.clicked.connect(self.delete_selected)
        bottom.addWidget(delbtn)
        bottom.addStretch(1)

        self.branch_filter.currentIndexChanged.connect(self.refresh_emps)
        self.month_combo.currentIndexChanged.connect(self.refresh_table)

        self.refresh_all()

    def refresh_all(self):
        self.refresh_branches()
        self.refresh_emps()
        self.refresh_table()

    def refresh_branches(self):
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            cur.execute("SELECT DISTINCT branch FROM employees ORDER BY branch")
            branches=[r[0] for r in cur.fetchall() if r[0]]
        finally:
            con.close()
        current=self.branch_filter.currentText()
        self.branch_filter.blockSignals(True)
        self.branch_filter.clear()
        self.branch_filter.addItem("كل الفروع")
        for b in branches:
            self.branch_filter.addItem(b)
        idx=self.branch_filter.findText(current)
        self.branch_filter.setCurrentIndex(idx if idx>=0 else 0)
        self.branch_filter.blockSignals(False)

    def refresh_emps(self):
        branch=self.branch_filter.currentText()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            if branch and branch!="كل الفروع":
                cur.execute("SELECT id, code, name FROM employees WHERE is_active=1 AND branch=? ORDER BY name", (branch,))
            else:
                cur.execute("SELECT id, code, name, branch FROM employees WHERE is_active=1 ORDER BY branch, name")
            rows=cur.fetchall()
        finally:
            con.close()
        self.emp_combo.clear()
        for r in rows:
            eid, code, name = r[0], r[1], r[2]
            self.emp_combo.addItem(f"{code} - {name}", eid)

    def month_value(self):
        txt=self.month_combo.currentText().strip()
        return txt if re.match(r"^\d{4}-\d{2}$", txt) else date.today().strftime("%Y-%m")

    def save_eval(self):
        if self.emp_combo.currentIndex()<0:
            _msg(self, "تنبيه", "اختر الموظف.", QMessageBox.Warning)
            return
        eid=int(self.emp_combo.currentData())
        month=self.month_value()
        s=int(self.service.value()); h=int(self.hygiene.value()); t=int(self.teamwork.value()); p=int(self.punctual.value()); sup=int(self.supervisor.value())
        total=s+h+t+p+sup
        note=self.note.text().strip()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            cur.execute("SELECT branch FROM employees WHERE id=?", (eid,))
            br=(cur.fetchone() or [""])[0]
            cur.execute(
                "INSERT INTO employee_evaluations(month, employee_id, branch, service, hygiene, teamwork, punctuality, supervisor, total, note) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (month, eid, br, s,h,t,p,sup,total,note)
            )
            con.commit()
        finally:
            con.close()
        self.note.clear()
        self.refresh_table()

    def refresh_table(self):
        month=self.month_value()
        branch=self.branch_filter.currentText()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            sql=("SELECT ev.id, ev.month, ev.branch, e.code, e.name, ev.service, ev.hygiene, ev.teamwork, ev.punctuality, ev.supervisor, ev.total "
                 "FROM employee_evaluations ev JOIN employees e ON e.id=ev.employee_id WHERE ev.month=?")
            args=[month]
            if branch and branch!="كل الفروع":
                sql+=" AND ev.branch=?"
                args.append(branch)
            sql+=" ORDER BY ev.total DESC, e.name ASC"
            cur.execute(sql, args)
            rows=cur.fetchall()
        finally:
            con.close()
        self.table.setRowCount(0)
        for r in rows:
            row=self.table.rowCount()
            self.table.insertRow(row)
            for c,val in enumerate(r):
                it=QTableWidgetItem("" if val is None else str(val))
                it.setFlags(it.flags() ^ Qt.ItemIsEditable)
                self.table.setItem(row, c, it)

    def selected_id(self):
        sel=self.table.selectionModel().selectedRows()
        if not sel: return None
        r=sel[0].row()
        try: return int(self.table.item(r,0).text())
        except: return None

    def delete_selected(self):
        rid=self.selected_id()
        if not rid:
            _msg(self, "تنبيه", "اختر تقييم من الجدول.", QMessageBox.Warning); return
        con=_connect(self.db_path)
        try:
            con.execute("DELETE FROM employee_evaluations WHERE id=?", (rid,))
            con.commit()
        finally:
            con.close()
        self.refresh_table()

    def show_top10(self):
        month=self.month_value()
        branch=self.branch_filter.currentText()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            sql=("SELECT e.code, e.name, ev.branch, ev.total "
                 "FROM employee_evaluations ev JOIN employees e ON e.id=ev.employee_id WHERE ev.month=?")
            args=[month]
            if branch and branch!="كل الفروع":
                sql+=" AND ev.branch=?"
                args.append(branch)
            sql+=" ORDER BY ev.total DESC LIMIT 10"
            cur.execute(sql,args)
            rows=cur.fetchall()
        finally:
            con.close()
        if not rows:
            _msg(self,"تنبيه","لا توجد تقييمات لهذا الشهر/الفلتر.", QMessageBox.Information); return
        lines=[f"أعلى 10 موظفين - شهر {month}:", ""]
        for code,name,br,total in rows:
            lines.append(f"- {br} | {code} | {name} | {total}/100")
        _msg(self, "أفضل الموظفين", "\n".join(lines), QMessageBox.Information)
