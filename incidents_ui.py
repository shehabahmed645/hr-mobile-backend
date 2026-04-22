
from __future__ import annotations
from datetime import date
import sqlite3
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPushButton,
    QComboBox, QSpinBox, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QDateEdit
)
from PySide6.QtCore import Qt, QDate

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

class IncidentsDialog(QDialog):
    """سجل المخالفات/الحوادث (إنذارات/ملاحظات/حوادث بسيطة)"""
    def __init__(self, db_path: str, apply_light_theme=None, parent=None):
        super().__init__(parent)
        self.db_path=db_path
        self.setWindowTitle("سجل المخالفات والحوادث")
        self.resize(1200, 720)
        if apply_light_theme:
            apply_light_theme(self)

        root=QVBoxLayout(self)

        top=QHBoxLayout()
        root.addLayout(top)

        self.branch_filter=QComboBox(); self.branch_filter.addItem("كل الفروع")
        self.emp_combo=QComboBox()

        self.inc_date=QDateEdit(); self.inc_date.setCalendarPopup(True); self.inc_date.setDate(QDate.currentDate())

        self.type_combo=QComboBox()
        self.type_combo.addItems(["إنذار", "مخالفة", "ملاحظة", "حادث/إصابة", "شكوى"])

        self.severity=QSpinBox(); self.severity.setRange(1,5); self.severity.setValue(2)
        self.action_taken=QLineEdit()
        self.note=QLineEdit()

        save=QPushButton("حفظ")
        save.clicked.connect(self.save_incident)
        refresh=QPushButton("تحديث")
        refresh.clicked.connect(self.refresh_all)

        fm=QFormLayout()
        fm.addRow("فلتر الفرع", self.branch_filter)
        fm.addRow("الموظف", self.emp_combo)
        fm.addRow("التاريخ", self.inc_date)
        fm.addRow("النوع", self.type_combo)
        fm.addRow("الدرجة (1-5)", self.severity)
        fm.addRow("الإجراء المتخذ", self.action_taken)
        fm.addRow("ملاحظة", self.note)

        top.addLayout(fm)
        top.addWidget(save)
        top.addWidget(refresh)
        top.addStretch(1)

        self.table=QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "ID","التاريخ","الفرع","كود","اسم الموظف","النوع","الدرجة","الإجراء","ملاحظة","تم الإنشاء"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setColumnHidden(0, True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.table)

        bottom=QHBoxLayout(); root.addLayout(bottom)
        delbtn=QPushButton("حذف المحدد")
        delbtn.clicked.connect(self.delete_selected)
        bottom.addWidget(delbtn)
        bottom.addStretch(1)

        self.branch_filter.currentIndexChanged.connect(self.refresh_emps)
        self.branch_filter.currentIndexChanged.connect(self.refresh_table)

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
        curtxt=self.branch_filter.currentText()
        self.branch_filter.blockSignals(True)
        self.branch_filter.clear()
        self.branch_filter.addItem("كل الفروع")
        for b in branches: self.branch_filter.addItem(b)
        idx=self.branch_filter.findText(curtxt)
        self.branch_filter.setCurrentIndex(idx if idx>=0 else 0)
        self.branch_filter.blockSignals(False)

    def refresh_emps(self):
        branch=self.branch_filter.currentText()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            if branch and branch!="كل الفروع":
                cur.execute("SELECT id, code, name FROM employees WHERE branch=? ORDER BY name", (branch,))
            else:
                cur.execute("SELECT id, code, name, branch FROM employees ORDER BY branch, name")
            rows=cur.fetchall()
        finally:
            con.close()
        self.emp_combo.clear()
        for r in rows:
            self.emp_combo.addItem(f"{r[1]} - {r[2]}", r[0])

    def save_incident(self):
        if self.emp_combo.currentIndex()<0:
            _msg(self,"تنبيه","اختر الموظف.", QMessageBox.Warning); return
        eid=int(self.emp_combo.currentData())
        d=self.inc_date.date().toString("yyyy-MM-dd")
        typ=self.type_combo.currentText()
        sev=int(self.severity.value())
        action=self.action_taken.text().strip()
        note=self.note.text().strip()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            cur.execute("SELECT branch FROM employees WHERE id=?", (eid,))
            br=(cur.fetchone() or [""])[0]
            cur.execute(
                "INSERT INTO employee_incidents(incident_date, employee_id, branch, incident_type, severity, action_taken, note, created_at) "
                "VALUES(?,?,?,?,?,?,?,datetime('now'))",
                (d, eid, br, typ, sev, action, note)
            )
            con.commit()
        finally:
            con.close()
        self.action_taken.clear(); self.note.clear()
        self.refresh_table()

    def refresh_table(self):
        branch=self.branch_filter.currentText()
        con=_connect(self.db_path)
        try:
            cur=con.cursor()
            sql=("SELECT i.id, i.incident_date, i.branch, e.code, e.name, i.incident_type, i.severity, "
                 "COALESCE(i.action_taken,''), COALESCE(i.note,''), COALESCE(i.created_at,'') "
                 "FROM employee_incidents i JOIN employees e ON e.id=i.employee_id ")
            args=[]
            if branch and branch!="كل الفروع":
                sql+=" WHERE i.branch=?"
                args.append(branch)
            sql+=" ORDER BY i.incident_date DESC, i.id DESC"
            cur.execute(sql,args)
            rows=cur.fetchall()
        finally:
            con.close()
        self.table.setRowCount(0)
        for r in rows:
            row=self.table.rowCount(); self.table.insertRow(row)
            for c,val in enumerate(r):
                it=QTableWidgetItem("" if val is None else str(val))
                it.setFlags(it.flags() ^ Qt.ItemIsEditable)
                self.table.setItem(row,c,it)

    def selected_id(self):
        sel=self.table.selectionModel().selectedRows()
        if not sel: return None
        r=sel[0].row()
        try: return int(self.table.item(r,0).text())
        except: return None

    def delete_selected(self):
        rid=self.selected_id()
        if not rid:
            _msg(self,"تنبيه","اختر سجل.", QMessageBox.Warning); return
        con=_connect(self.db_path)
        try:
            con.execute("DELETE FROM employee_incidents WHERE id=?", (rid,))
            con.commit()
        finally:
            con.close()
        self.refresh_table()
