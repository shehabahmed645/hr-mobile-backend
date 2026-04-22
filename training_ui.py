
from __future__ import annotations
from datetime import date, datetime, timedelta
import sqlite3
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QCheckBox, QDateEdit, QMessageBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QSpinBox, QTextEdit
)
from PySide6.QtCore import Qt, QDate

def _msg(parent, title, text, icon=QMessageBox.Information):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.Ok)
    box.setStyleSheet("QMessageBox, QDialog{background:#fff;color:#111827;} QLabel{color:#111827;} QPushButton{min-width:90px;padding:6px 12px;}")
    box.exec()

def _connect(db_path: str):
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    return con

class TrainingDialog(QDialog):
    """
    التدريب والاعتماد:
    - إدارة الدورات (Training Courses)
    - تسجيل إكمال دورة لموظف + تاريخ انتهاء
    - تنبيهات قرب انتهاء الاعتماد
    """
    def __init__(self, db_path: str, apply_light_theme=None, parent=None):
        super().__init__(parent)
        self.db_path = db_path
        self.setWindowTitle("التدريب والاعتماد")
        self.resize(1100, 700)
        if apply_light_theme:
            apply_light_theme(self)

        root = QVBoxLayout(self)

        # Top: course management
        top = QHBoxLayout()
        root.addLayout(top)

        self.course_name = QLineEdit()
        self.course_valid_months = QSpinBox()
        self.course_valid_months.setRange(0, 120)
        self.course_valid_months.setValue(12)
        self.course_mandatory = QCheckBox("إلزامي")
        add_course = QPushButton("إضافة دورة")
        add_course.clicked.connect(self.add_course)

        fm = QFormLayout()
        fm.addRow("اسم الدورة", self.course_name)
        fm.addRow("مدة الصلاحية (شهور)", self.course_valid_months)
        fm.addRow("", self.course_mandatory)
        top.addLayout(fm)
        top.addWidget(add_course)

        refresh = QPushButton("تحديث")
        refresh.clicked.connect(self.refresh_all)
        top.addStretch(1)
        top.addWidget(refresh)

        # Middle: Assign training to employee
        mid = QHBoxLayout()
        root.addLayout(mid)

        self.emp_combo = QComboBox()
        self.branch_filter = QComboBox()
        self.branch_filter.addItem("كل الفروع")
        self.course_combo = QComboBox()

        self.completed_date = QDateEdit()
        self.completed_date.setCalendarPopup(True)
        self.completed_date.setDate(QDate.currentDate())

        self.expiry_date = QDateEdit()
        self.expiry_date.setCalendarPopup(True)
        self.expiry_date.setDate(QDate.currentDate().addMonths(12))

        self.notes = QLineEdit()

        save = QPushButton("حفظ اعتماد الموظف")
        save.clicked.connect(self.save_employee_training)

        alerts = QPushButton("تنبيهات قرب الانتهاء (30 يوم)")
        alerts.clicked.connect(self.show_expiring)

        fm2 = QFormLayout()
        fm2.addRow("فلتر الفرع", self.branch_filter)
        fm2.addRow("الموظف", self.emp_combo)
        fm2.addRow("الدورة", self.course_combo)
        fm2.addRow("تاريخ الإكمال", self.completed_date)
        fm2.addRow("تاريخ الانتهاء", self.expiry_date)
        fm2.addRow("ملاحظات", self.notes)

        mid.addLayout(fm2)
        mid.addWidget(save)
        mid.addWidget(alerts)
        mid.addStretch(1)

        # Table
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "ID", "الفرع", "كود", "اسم الموظف", "الدورة", "الإكمال", "الانتهاء", "ملاحظات"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setColumnHidden(0, True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.table)

        # Bottom actions
        bottom = QHBoxLayout()
        root.addLayout(bottom)
        delete_btn = QPushButton("حذف السجل المحدد")
        delete_btn.clicked.connect(self.delete_selected)
        bottom.addWidget(delete_btn)
        bottom.addStretch(1)

        self.branch_filter.currentIndexChanged.connect(self.refresh_employees)

        self.refresh_all()

    def refresh_all(self):
        self.refresh_branches()
        self.refresh_courses()
        self.refresh_employees()
        self.refresh_table()

    def refresh_branches(self):
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            cur.execute("SELECT DISTINCT branch FROM employees ORDER BY branch")
            branches = [r[0] for r in cur.fetchall() if r[0]]
        finally:
            con.close()
        self.branch_filter.blockSignals(True)
        current = self.branch_filter.currentText()
        self.branch_filter.clear()
        self.branch_filter.addItem("كل الفروع")
        for b in branches:
            self.branch_filter.addItem(b)
        # restore
        idx = self.branch_filter.findText(current)
        self.branch_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.branch_filter.blockSignals(False)

    def refresh_courses(self):
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            cur.execute("SELECT id, name, valid_months FROM training_courses ORDER BY name")
            rows = cur.fetchall()
        finally:
            con.close()
        self.course_combo.clear()
        for cid, name, vm in rows:
            label = f"{name} ({vm} شهر)" if vm else name
            self.course_combo.addItem(label, cid)

    def refresh_employees(self):
        branch = self.branch_filter.currentText()
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            if branch and branch != "كل الفروع":
                cur.execute("SELECT id, code, name FROM employees WHERE branch=? AND is_active=1 ORDER BY name", (branch,))
            else:
                cur.execute("SELECT id, code, name FROM employees WHERE is_active=1 ORDER BY branch, name")
            rows = cur.fetchall()
        finally:
            con.close()
        self.emp_combo.clear()
        for eid, code, name in rows:
            self.emp_combo.addItem(f"{code} - {name}", eid)

    def add_course(self):
        name = self.course_name.text().strip()
        if not name:
            _msg(self, "تنبيه", "اكتب اسم الدورة أولاً.", QMessageBox.Warning)
            return
        vm = int(self.course_valid_months.value())
        mandatory = 1 if self.course_mandatory.isChecked() else 0
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            cur.execute("INSERT INTO training_courses(name, valid_months, mandatory) VALUES(?,?,?)", (name, vm, mandatory))
            con.commit()
        except sqlite3.IntegrityError:
            _msg(self, "تنبيه", "هذه الدورة موجودة بالفعل.", QMessageBox.Warning)
        finally:
            con.close()
        self.course_name.clear()
        self.refresh_courses()

    def save_employee_training(self):
        if self.emp_combo.currentIndex() < 0 or self.course_combo.currentIndex() < 0:
            _msg(self, "تنبيه", "اختر الموظف والدورة.", QMessageBox.Warning)
            return
        eid = int(self.emp_combo.currentData())
        cid = int(self.course_combo.currentData())
        comp = self.completed_date.date().toString("yyyy-MM-dd")
        exp = self.expiry_date.date().toString("yyyy-MM-dd")
        notes = self.notes.text().strip()

        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            cur.execute("SELECT branch, code, name FROM employees WHERE id=?", (eid,))
            emp = cur.fetchone()
            branch = emp[0] if emp else ""
            cur.execute(
                "INSERT INTO employee_training(employee_id, course_id, branch, completed_date, expiry_date, notes) "
                "VALUES(?,?,?,?,?,?)",
                (eid, cid, branch, comp, exp, notes)
            )
            con.commit()
        finally:
            con.close()

        self.notes.clear()
        self.refresh_table()

    def refresh_table(self):
        branch = self.branch_filter.currentText()
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            sql = (
                "SELECT et.id, et.branch, e.code, e.name, c.name, et.completed_date, et.expiry_date, COALESCE(et.notes,'') "
                "FROM employee_training et "
                "JOIN employees e ON e.id = et.employee_id "
                "JOIN training_courses c ON c.id = et.course_id "
            )
            args = []
            if branch and branch != "كل الفروع":
                sql += " WHERE et.branch=? "
                args.append(branch)
            sql += " ORDER BY et.expiry_date ASC, e.name ASC"
            cur.execute(sql, args)
            rows = cur.fetchall()
        finally:
            con.close()

        self.table.setRowCount(0)
        for r in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for c, val in enumerate(r):
                it = QTableWidgetItem("" if val is None else str(val))
                it.setFlags(it.flags() ^ Qt.ItemIsEditable)
                self.table.setItem(row, c, it)

        # highlight expiring soon
        today = date.today()
        for row in range(self.table.rowCount()):
            exp_txt = self.table.item(row, 6).text().strip()
            try:
                exp_dt = datetime.strptime(exp_txt, "%Y-%m-%d").date()
                if exp_dt <= today + timedelta(days=30):
                    for c in range(1, 8):
                        self.table.item(row, c).setBackground(Qt.yellow)
            except Exception:
                pass

    def selected_id(self):
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            return None
        r = sel[0].row()
        try:
            return int(self.table.item(r, 0).text())
        except Exception:
            return None

    def delete_selected(self):
        rid = self.selected_id()
        if not rid:
            _msg(self, "تنبيه", "اختر سجل من الجدول.", QMessageBox.Warning)
            return
        con = _connect(self.db_path)
        try:
            con.execute("DELETE FROM employee_training WHERE id=?", (rid,))
            con.commit()
        finally:
            con.close()
        self.refresh_table()

    def show_expiring(self):
        branch = self.branch_filter.currentText()
        con = _connect(self.db_path)
        try:
            cur = con.cursor()
            sql = (
                "SELECT e.code, e.name, et.branch, c.name, et.expiry_date "
                "FROM employee_training et "
                "JOIN employees e ON e.id=et.employee_id "
                "JOIN training_courses c ON c.id=et.course_id "
                "WHERE date(et.expiry_date) <= date('now','+30 day') "
            )
            args=[]
            if branch and branch != "كل الفروع":
                sql += " AND et.branch=? "
                args.append(branch)
            sql += " ORDER BY et.expiry_date ASC"
            cur.execute(sql, args)
            rows=cur.fetchall()
        finally:
            con.close()
        if not rows:
            _msg(self, "تنبيه", "لا توجد اعتمادات قاربت على الانتهاء خلال 30 يوم.", QMessageBox.Information)
            return
        lines=["قائمة اعتمادات قرب الانتهاء (30 يوم):", ""]
        for code,name,br,cname,exp in rows[:200]:
            lines.append(f"- {br} | {code} | {name} | {cname} | ينتهي: {exp}")
        _msg(self, "تنبيه قرب الانتهاء", "\n".join(lines), QMessageBox.Information)
