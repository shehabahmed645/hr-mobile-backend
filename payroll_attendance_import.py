
from __future__ import annotations

from datetime import date, datetime
import calendar as _cal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QComboBox,
    QScrollArea, QWidget, QCheckBox, QTableWidget, QTableWidgetItem, QMessageBox
)

from models import Employee, Attendance, PayrollRun, PayrollLine


def _month_days(year: int, month: int) -> int:
    return _cal.monthrange(year, month)[1]


def _parse_month(yyyy_mm: str):
    s = (yyyy_mm or "").strip()
    if len(s) != 7 or s[4] != "-":
        return None
    try:
        y = int(s[:4]); m = int(s[5:7])
        if 1 <= m <= 12:
            return y, m
    except Exception:
        pass
    return None


def _msg(parent, title, text, icon=QMessageBox.Information):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setTextFormat(Qt.PlainText)
    box.exec()


class PayrollAttendanceImportDialog(QDialog):
    """
    نافذة الربط الاختياري (حسب اختيار المستخدم):
    - اختيار الشهر
    - اختيار الفروع (متعدد)
    - اختيار طريقة التطبيق
    - معاينة قبل التطبيق
    - تطبيق نهائي
    """
    def __init__(self, session_factory, default_month: str = "", default_branch: str = ""):
        super().__init__()
        self.session_factory = session_factory
        self.setWindowTitle("استيراد الحضور (اختياري)")
        self.setMinimumWidth(980)
        self._preview_rows = []  # (run_id, line_id, days_in_month, present, absent, est_deduct)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("استيراد الحضور للمرتبات — (اختياري)")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:16px;font-weight:700;")
        root.addWidget(title)

        # Controls row 1
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("الشهر (YYYY-MM):"))
        self.txt_month = QLineEdit()
        self.txt_month.setPlaceholderText("مثال: 2026-03")
        self.txt_month.setText(default_month or datetime.now().strftime("%Y-%m"))
        r1.addWidget(self.txt_month, 1)

        r1.addWidget(QLabel("طريقة التطبيق:"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems([
            "خصم الغياب فقط (deduction_days)",
            "حساب أيام العمل فقط (days_worked)",
            "أيام العمل + خصم الغياب (كلاهما)",
        ])
        r1.addWidget(self.cmb_mode, 1)

        self.chk_enable = QCheckBox("تفعيل الربط لهذا الشهر (لن يحدث شيء بدون تفعيل)")
        self.chk_enable.setChecked(False)
        r1.addWidget(self.chk_enable, 2)

        root.addLayout(r1)

        # Branch selector (multi)
        br_lab = QLabel("اختيار الفروع (متعدد):")
        br_lab.setAlignment(Qt.AlignRight)
        root.addWidget(br_lab)

        self.br_checks = []
        br_container = QWidget()
        br_layout = QHBoxLayout(br_container)
        br_layout.setContentsMargins(0, 0, 0, 0)
        br_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_l = QHBoxLayout(inner)
        inner_l.setContentsMargins(8, 8, 8, 8)
        inner_l.setSpacing(10)

        branches = self._load_branches()
        if not branches:
            branches = ["(بدون فروع)"]

        # create checkboxes in 2 rows style by wrapping via QWidget+VBox? Keep simple horizontal flow
        for b in branches:
            cb = QCheckBox(b)
            if default_branch and b == default_branch:
                cb.setChecked(True)
            self.br_checks.append(cb)
            inner_l.addWidget(cb)

        inner_l.addStretch(1)
        scroll.setWidget(inner)
        root.addWidget(scroll)

        # Action buttons
        actions = QHBoxLayout()
        self.btn_preview = QPushButton("معاينة")
        self.btn_apply = QPushButton("تطبيق")
        self.btn_close = QPushButton("إغلاق")
        actions.addStretch(1)
        actions.addWidget(self.btn_preview)
        actions.addWidget(self.btn_apply)
        actions.addWidget(self.btn_close)
        root.addLayout(actions)

        # Preview table
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "الفرع", "الموظف", "الكود", "أيام الشهر", "حضور", "غياب",
            "deduction_days", "days_worked", "تقدير خصم (تقريب)"
        ])
        root.addWidget(self.table, 1)

        note = QLabel("ملاحظة: التقدير = (الراتب/30) × أيام الغياب (تقريب). لن يتم التطبيق إلا بعد الضغط على 'تطبيق'.")
        note.setWordWrap(True)
        note.setAlignment(Qt.AlignRight)
        root.addWidget(note)

        self.btn_close.clicked.connect(self.close)
        self.btn_preview.clicked.connect(self.preview)
        self.btn_apply.clicked.connect(self.apply)

    def _load_branches(self):
        with self.session_factory() as s:
            brs = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        return brs

    def _selected_branches(self):
        sel = [cb.text().strip() for cb in self.br_checks if cb.isChecked() and cb.text().strip()]
        return sel

    def preview(self):
        month = self.txt_month.text().strip()
        parsed = _parse_month(month)
        if not parsed:
            _msg(self, "خطأ", "اكتب الشهر بصيغة YYYY-MM (مثال: 2026-03).", QMessageBox.Warning)
            return
        y, m = parsed
        days = _month_days(y, m)

        branches = self._selected_branches()
        if not branches:
            _msg(self, "الفروع", "اختر فرع واحد على الأقل للمعاينة.", QMessageBox.Warning)
            return

        mode = self.cmb_mode.currentText()

        rows_view = []
        self._preview_rows = []

        with self.session_factory() as s:
            for br in branches:
                runs = s.query(PayrollRun).filter(PayrollRun.month == month, PayrollRun.branch == br).all()
                if not runs:
                    continue
                run_ids = [r.id for r in runs]
                lines = s.query(PayrollLine).filter(PayrollLine.payroll_run_id.in_(run_ids)).all()
                if not lines:
                    continue

                emp_ids = list({ln.employee_id for ln in lines})
                emps = {e.id: e for e in s.query(Employee).filter(Employee.id.in_(emp_ids)).all()}

                first = date(y, m, 1)
                last = date(y, m, days)
                atts = s.query(Attendance).filter(
                    Attendance.employee_id.in_(emp_ids),
                    Attendance.day >= first,
                    Attendance.day <= last
                ).all()
                abs_map = {}
                for a in atts:
                    abs_map[a.employee_id] = abs_map.get(a.employee_id, 0) + (1 if a.absent else 0)

                for ln in lines:
                    e = emps.get(ln.employee_id)
                    if not e:
                        continue
                    absent = abs_map.get(e.id, 0)
                    present = max(days - absent, 0)

                    # What will be applied
                    ded_days = absent if "خصم الغياب" in mode or "كلاهما" in mode else ln.deduction_days
                    work_days = present if "أيام العمل" in mode or "كلاهما" in mode else ln.days_worked

                    base_salary = float(getattr(ln, "base_salary", 0.0) or 0.0)
                    if base_salary <= 0:
                        base_salary = float(getattr(e, "salary", 0.0) or 0.0)
                    est = round((base_salary / 30.0) * absent, 2) if base_salary > 0 else 0.0

                    rows_view.append((br, e.name, e.code, days, present, absent, ded_days, work_days, est))
                    self._preview_rows.append((ln.id, ded_days, work_days, absent, present))

        self.table.setRowCount(0)
        for r in rows_view:
            rr = self.table.rowCount()
            self.table.insertRow(rr)
            for c, val in enumerate(r):
                it = QTableWidgetItem(str(val))
                if c >= 3:
                    it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(rr, c, it)

        if not rows_view:
            _msg(self, "تنبيه", "لم يتم العثور على مرتبات محسوبة لهذا الشهر/الفروع المختارة. (قم بتحميل/حساب المرتبات أولاً).", QMessageBox.Warning)

    def apply(self):
        if not self.chk_enable.isChecked():
            _msg(self, "موقوف", "الربط غير مُفعل. فعّل خيار (تفعيل الربط لهذا الشهر) ثم اضغط تطبيق.", QMessageBox.Warning)
            return

        month = self.txt_month.text().strip()
        parsed = _parse_month(month)
        if not parsed:
            _msg(self, "خطأ", "اكتب الشهر بصيغة YYYY-MM (مثال: 2026-03).", QMessageBox.Warning)
            return

        if not self._preview_rows:
            _msg(self, "معاينة", "اعمل (معاينة) أولاً قبل التطبيق.", QMessageBox.Warning)
            return

        mode = self.cmb_mode.currentText()

        # Confirm
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("تأكيد")
        box.setText("هل تريد تطبيق بيانات الحضور على المرتبات للفروع المختارة؟\nلن يتم التراجع تلقائيًا.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        res = box.exec()
        if res != QMessageBox.Yes:
            return

        with self.session_factory() as s:
            # update payroll lines
            for (line_id, ded_days, work_days, absent, present) in self._preview_rows:
                ln = s.get(PayrollLine, line_id)
                if not ln:
                    continue

                if "خصم الغياب" in mode or "كلاهما" in mode:
                    ln.deduction_days = float(ded_days)

                if "أيام العمل" in mode or "كلاهما" in mode:
                    ln.days_worked = float(work_days)

            s.commit()

        _msg(self, "تم", "تم تطبيق الحضور على المرتبات بنجاح.\nالآن افتح شاشة المرتبات واضغط (تحديث البيانات) لرؤية النتائج.")
