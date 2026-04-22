from __future__ import annotations

from datetime import date, datetime, timedelta
import calendar as _cal
import json
import sqlite3

from PySide6.QtCore import Qt, QSize, QDate, QPoint
from PySide6.QtGui import QColor, QPainter, QPdfWriter, QPageLayout, QPageSize, QTextOption, QPixmap, QPolygon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QComboBox, QDateEdit, QTableWidget, QTableWidgetItem,
    QMessageBox, QHeaderView, QAbstractItemView, QFileDialog, QCheckBox, QSpinBox,
    QLineEdit, QFrame, QTextEdit, QDialog, QTabWidget, QSizePolicy, QButtonGroup
)
from export_engine import export_table_to_excel as unified_export_table_to_excel, export_widget_to_pdf as unified_export_widget_to_pdf


from models import Employee, Attendance


def _msg(parent: QWidget, title: str, text: str, icon=QMessageBox.Information):
    box = QMessageBox(parent)
    try:
        box.setStyleSheet(_light_stylesheet())
    except Exception:
        pass
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setTextFormat(Qt.PlainText)
    box.exec()


def _safe_int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default


def _month_days(year: int, month: int) -> int:
    return _cal.monthrange(year, month)[1]


def _db_path() -> str:
    from db import resolve_db_path, ensure_schema  # type: ignore
    dbp = resolve_db_path("hr.db")
    try:
        ensure_schema(dbp)
    except Exception:
        pass
    return dbp


def _write_audit(username: str | None, action: str, month: str = "", branch: str = "", details: dict | str | None = None):
    try:
        payload = details if isinstance(details, str) else json.dumps(details or {}, ensure_ascii=False)
        con = sqlite3.connect(_db_path())
        cur = con.cursor()
        cur.execute(
            "INSERT INTO audit_log (created_at, username, action, month, branch, details) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), str(username or "system"), str(action), str(month or ""), str(branch or ""), payload)
        )
        con.commit()
        con.close()
    except Exception:
        pass


def _validate_attendance_date(input_date: date, hire_date: date | None = None):
    today = date.today()
    if input_date > today:
        return False, "لا يمكن تسجيل أو تعديل حضور بتاريخ مستقبلي"
    if abs(input_date.year - today.year) > 1:
        return False, "السنة غير منطقية بالنسبة للتاريخ الحالي"
    if hire_date and input_date < hire_date:
        return False, "لا يمكن تسجيل حضور قبل تاريخ التعيين"
    return True, ""


def _status_text_and_rank(expiry: date | None):
    if not expiry:
        return "", 9
    days = (expiry - date.today()).days
    if days < 0:
        return f"منتهي منذ {abs(days)} يوم", 0
    if days <= 30:
        return f"أقل من 30 يوم ({days})", 1
    return f"سارية ({days} يوم)", 2




def _light_stylesheet() -> str:
    return (
        "QWidget{background:#F8FAFC;color:#0F172A;}"
        "QDialog{background:#F8FAFC;color:#0F172A;}"
        "QLabel{color:#0F172A;}"
        "QFrame{background:#FFFFFF;border:1px solid #D9E2EC;border-radius:10px;}"
        "QLineEdit,QComboBox,QDateEdit,QSpinBox,QTextEdit{background:#FFFFFF;color:#0F172A;border:1px solid #CBD5E1;border-radius:8px;padding:6px;}"
        "QPushButton{background:#2563EB;color:white;border:none;border-radius:8px;padding:6px 12px;font-weight:700;}"
        "QPushButton:hover{background:#1D4ED8;}"
        "QPushButton:pressed{background:#1E40AF;}"
        "QTableWidget{background:#FFFFFF;color:#0F172A;gridline-color:#D9E2EC;border:1px solid #D9E2EC;}"
        "QHeaderView::section{background:#2F5DA8;color:#FFFFFF;padding:6px;border:1px solid #D5DFEF;font-weight:700;}"
        "QTabWidget::pane{border:1px solid #D9E2EC;background:#FFFFFF;}"
        "QTabBar::tab{background:#EEF2FF;color:#0F172A;padding:8px 14px;border:1px solid #CBD5E1;border-bottom:none;border-top-left-radius:8px;border-top-right-radius:8px;}"
        "QTabBar::tab:selected{background:#FFFFFF;font-weight:800;}"
        "QMessageBox{background:#F8FAFC;color:#0F172A;}"
    )


def _apply_light_theme(widget: QWidget):
    try:
        widget.setStyleSheet(_light_stylesheet())
    except Exception:
        pass


class _ChartMixin:
    def _color_for_text(self, key: str) -> QColor:
        key = (key or "").strip()
        if not key:
            return QColor("#2563EB")
        h = 0
        for ch in key:
            h = (h * 31 + ord(ch)) & 0xFFFFFFFF
        hue = h % 360
        col = QColor()
        col.setHsv(hue, 140, 220)
        return col

    def _draw_bar_chart(self, title: str, data: list[tuple[str, float]], w: int = 960, h: int = 300, three_d: bool = True, value_formatter=None, label_max_chars: int = 14) -> QPixmap:
        pm = QPixmap(max(320, w), max(180, h))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        try:
            p.setRenderHint(QPainter.Antialiasing, True)
            W, H = pm.width(), pm.height()
            p.setPen(QColor("#D9E2EC"))
            p.drawRoundedRect(1, 1, W - 2, H - 2, 10, 10)
            p.setPen(QColor("#111827"))
            p.drawText(12, 20, title)
            if not data:
                p.setPen(QColor("#6B7280"))
                p.drawText(12, 44, "لا توجد بيانات.")
                return pm
            left, top, right, bottom = 18, 44, W - 18, H - 22
            cw, ch = right - left, bottom - top
            maxv = max(v for _, v in data) or 1.0
            n = len(data)
            bar_w = max(20, int(cw / max(1, n) * 0.58))
            gap = max(8, int((cw - bar_w * n) / max(1, n + 1)))
            x = left + gap
            p.setPen(QColor("#94A3B8"))
            p.drawLine(left, bottom, right, bottom)
            depth = 7
            for label, v in data:
                bh = int((v / maxv) * (ch - 34))
                y = bottom - bh
                base_col = self._color_for_text(label)
                if three_d and bh > 0:
                    side = QColor(base_col); side.setHsv(side.hue(), max(0, side.saturation()-20), max(0, side.value()-40))
                    topc = QColor(base_col); topc.setHsv(topc.hue(), max(0, topc.saturation()-10), min(255, topc.value()+10))
                    p.setPen(Qt.NoPen)
                    p.setBrush(side)
                    p.drawPolygon(QPolygon([QPoint(x+bar_w, y), QPoint(x+bar_w+depth, y-depth), QPoint(x+bar_w+depth, bottom-depth), QPoint(x+bar_w, bottom)]))
                    p.setBrush(topc)
                    p.drawPolygon(QPolygon([QPoint(x, y), QPoint(x+depth, y-depth), QPoint(x+bar_w+depth, y-depth), QPoint(x+bar_w, y)]))
                p.setPen(Qt.NoPen)
                p.setBrush(base_col)
                p.drawRoundedRect(x, y, bar_w, bh, 5, 5)
                p.setPen(QColor("#111827"))
                shown = value_formatter(v) if callable(value_formatter) else f"{v:,.0f}"
                p.drawText(x-10, y-18, bar_w+20, 26, Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap, shown)
                p.setPen(QColor("#374151"))
                p.drawText(x-16, bottom+2, bar_w+32, 30, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, str(label)[:label_max_chars])
                x += bar_w + gap
            return pm
        finally:
            p.end()

    def _set_safe_chart(self, label: QLabel, pixmap: QPixmap | None, max_width: int = 1500):
        try:
            if pixmap is None or pixmap.isNull():
                label.clear(); return
            pm = pixmap
            if max_width and pm.width() > max_width:
                pm = pm.scaledToWidth(max_width, Qt.SmoothTransformation)
            label.setPixmap(pm)
            label.setAlignment(Qt.AlignCenter)
        except Exception:
            try: label.clear()
            except Exception: pass


def _pct(part: float, whole: float) -> float:
    try:
        part = float(part or 0); whole = float(whole or 0)
        return round((part / whole) * 100.0, 2) if whole else 0.0
    except Exception:
        return 0.0


def _fmt_money(v: float) -> str:
    try:
        return f"{float(v or 0):,.2f}"
    except Exception:
        return "0.00"


def _ensure_attendance_time_schema():
    try:
        con = sqlite3.connect(_db_path())
        cur = con.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attendance_shift_rules (
                employee_id INTEGER PRIMARY KEY,
                expected_in TEXT,
                expected_out TEXT,
                cross_midnight INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attendance_time_logs (
                employee_id INTEGER NOT NULL,
                day TEXT NOT NULL,
                expected_in TEXT,
                expected_out TEXT,
                actual_in TEXT,
                actual_out TEXT,
                cross_midnight INTEGER DEFAULT 0,
                late_minutes INTEGER DEFAULT 0,
                early_leave_minutes INTEGER DEFAULT 0,
                shift_minutes INTEGER DEFAULT 0,
                estimated_deduction REAL DEFAULT 0,
                PRIMARY KEY (employee_id, day)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attendance_day_adjustments (
                employee_id INTEGER NOT NULL,
                day TEXT NOT NULL,
                paid_leave INTEGER DEFAULT 0,
                absence_units REAL DEFAULT NULL,
                overtime_minutes INTEGER DEFAULT 0,
                note TEXT DEFAULT '',
                updated_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (employee_id, day)
            )
        """)
        con.commit()
        con.close()
    except Exception:
        pass


def _parse_hhmm(value: str | None):
    s = (value or '').strip()
    if not s:
        return None
    try:
        hh, mm = s.split(':', 1)
        hh = int(hh); mm = int(mm)
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh * 60 + mm
    except Exception:
        return None
    return None


def _safe_hhmm(value: str | None) -> str:
    mins = _parse_hhmm(value)
    if mins is None:
        return ''
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _fmt_minutes(total_mins: int) -> str:
    total_mins = max(0, int(total_mins or 0))
    h = total_mins // 60
    m = total_mins % 60
    return f"{h:02d}:{m:02d}"


def _compute_shift_metrics(expected_in: str | None, expected_out: str | None, actual_in: str | None, actual_out: str | None, cross_midnight: bool):
    ein = _parse_hhmm(expected_in)
    eout = _parse_hhmm(expected_out)
    ain = _parse_hhmm(actual_in)
    aout = _parse_hhmm(actual_out)
    if None in (ein, eout, ain, aout):
        return 0, 0, 0
    if cross_midnight or eout <= ein:
        eout += 24 * 60
        if aout <= ain:
            aout += 24 * 60
    shift_minutes = max(1, eout - ein)
    late = max(0, ain - ein)
    early = max(0, eout - aout)
    return late, early, shift_minutes


def _get_shift_rules(employee_ids: list[int]):
    _ensure_attendance_time_schema()
    if not employee_ids:
        return {}
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    placeholders = ','.join(['?'] * len(employee_ids))
    cur.execute(f"SELECT employee_id, expected_in, expected_out, cross_midnight FROM attendance_shift_rules WHERE employee_id IN ({placeholders})", employee_ids)
    rows = {int(r[0]): {'expected_in': _safe_hhmm(r[1]), 'expected_out': _safe_hhmm(r[2]), 'cross_midnight': bool(r[3])} for r in cur.fetchall()}
    con.close()
    return rows


def _get_time_logs(employee_ids: list[int], day_value: date):
    _ensure_attendance_time_schema()
    if not employee_ids:
        return {}
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    placeholders = ','.join(['?'] * len(employee_ids))
    params = employee_ids + [day_value.isoformat()]
    cur.execute(f"SELECT employee_id, expected_in, expected_out, actual_in, actual_out, cross_midnight, late_minutes, early_leave_minutes, shift_minutes, estimated_deduction FROM attendance_time_logs WHERE employee_id IN ({placeholders}) AND day = ?", params)
    rows = {}
    for r in cur.fetchall():
        rows[int(r[0])] = {
            'expected_in': _safe_hhmm(r[1]), 'expected_out': _safe_hhmm(r[2]),
            'actual_in': _safe_hhmm(r[3]), 'actual_out': _safe_hhmm(r[4]),
            'cross_midnight': bool(r[5]), 'late_minutes': _safe_int(r[6]),
            'early_leave_minutes': _safe_int(r[7]), 'shift_minutes': _safe_int(r[8]),
            'estimated_deduction': float(r[9] or 0),
        }
    con.close()
    return rows


def _save_shift_rules(rows: list[dict]):
    _ensure_attendance_time_schema()
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    for row in rows:
        cur.execute("""
            INSERT INTO attendance_shift_rules (employee_id, expected_in, expected_out, cross_midnight, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(employee_id) DO UPDATE SET
                expected_in=excluded.expected_in,
                expected_out=excluded.expected_out,
                cross_midnight=excluded.cross_midnight,
                updated_at=excluded.updated_at
        """, (int(row['employee_id']), _safe_hhmm(row.get('expected_in')), _safe_hhmm(row.get('expected_out')), 1 if row.get('cross_midnight') else 0, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    con.commit()
    con.close()


def _save_time_logs(rows: list[dict]):
    _ensure_attendance_time_schema()
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    for row in rows:
        cur.execute("""
            INSERT INTO attendance_time_logs (employee_id, day, expected_in, expected_out, actual_in, actual_out, cross_midnight, late_minutes, early_leave_minutes, shift_minutes, estimated_deduction)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, day) DO UPDATE SET
                expected_in=excluded.expected_in,
                expected_out=excluded.expected_out,
                actual_in=excluded.actual_in,
                actual_out=excluded.actual_out,
                cross_midnight=excluded.cross_midnight,
                late_minutes=excluded.late_minutes,
                early_leave_minutes=excluded.early_leave_minutes,
                shift_minutes=excluded.shift_minutes,
                estimated_deduction=excluded.estimated_deduction
        """, (int(row['employee_id']), str(row['day']), _safe_hhmm(row.get('expected_in')), _safe_hhmm(row.get('expected_out')), _safe_hhmm(row.get('actual_in')), _safe_hhmm(row.get('actual_out')), 1 if row.get('cross_midnight') else 0, _safe_int(row.get('late_minutes')), _safe_int(row.get('early_leave_minutes')), _safe_int(row.get('shift_minutes')), float(row.get('estimated_deduction') or 0)))
    con.commit()
    con.close()


def _move_time_logs(from_day: date, to_day: date, branch: str = ''):
    _ensure_attendance_time_schema()
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    if branch and branch != '(بدون فروع)':
        cur.execute("""
            SELECT l.employee_id, l.expected_in, l.expected_out, l.actual_in, l.actual_out, l.cross_midnight, l.late_minutes, l.early_leave_minutes, l.shift_minutes, l.estimated_deduction
            FROM attendance_time_logs l
            JOIN employees e ON e.id = l.employee_id
            WHERE l.day = ? AND e.branch = ?
        """, (from_day.isoformat(), branch))
    else:
        cur.execute("SELECT employee_id, expected_in, expected_out, actual_in, actual_out, cross_midnight, late_minutes, early_leave_minutes, shift_minutes, estimated_deduction FROM attendance_time_logs WHERE day = ?", (from_day.isoformat(),))
    rows = cur.fetchall()
    for r in rows:
        cur.execute("""
            INSERT INTO attendance_time_logs (employee_id, day, expected_in, expected_out, actual_in, actual_out, cross_midnight, late_minutes, early_leave_minutes, shift_minutes, estimated_deduction)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, day) DO UPDATE SET
                expected_in=excluded.expected_in, expected_out=excluded.expected_out, actual_in=excluded.actual_in, actual_out=excluded.actual_out,
                cross_midnight=excluded.cross_midnight, late_minutes=excluded.late_minutes, early_leave_minutes=excluded.early_leave_minutes,
                shift_minutes=excluded.shift_minutes, estimated_deduction=excluded.estimated_deduction
        """, (r[0], to_day.isoformat(), r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]))
        cur.execute("DELETE FROM attendance_time_logs WHERE employee_id = ? AND day = ?", (r[0], from_day.isoformat()))

    con.commit()
    con.close()


def _get_day_adjustments(employee_ids: list[int], day_value: date):
    _ensure_attendance_time_schema()
    if not employee_ids:
        return {}
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    placeholders = ','.join(['?'] * len(employee_ids))
    cur.execute(f"SELECT employee_id, paid_leave, absence_units, overtime_minutes, note FROM attendance_day_adjustments WHERE employee_id IN ({placeholders}) AND day = ?", employee_ids + [day_value.isoformat()])
    rows = {}
    for eid, paid, units, overtime, note in cur.fetchall():
        rows[int(eid)] = {
            'paid_leave': bool(paid),
            'absence_units': (None if units is None else float(units)),
            'overtime_minutes': _safe_int(overtime),
            'note': note or '',
        }
    con.close()
    return rows


def _get_day_adjustments_range(employee_ids: list[int], first_day: date, last_day: date):
    _ensure_attendance_time_schema()
    if not employee_ids:
        return {}
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    placeholders = ','.join(['?'] * len(employee_ids))
    cur.execute(f"SELECT employee_id, day, paid_leave, absence_units, overtime_minutes, note FROM attendance_day_adjustments WHERE employee_id IN ({placeholders}) AND day >= ? AND day <= ?", employee_ids + [first_day.isoformat(), last_day.isoformat()])
    rows = {}
    for eid, day_txt, paid, units, overtime, note in cur.fetchall():
        rows[(int(eid), str(day_txt))] = {
            'paid_leave': bool(paid),
            'absence_units': (None if units is None else float(units)),
            'overtime_minutes': _safe_int(overtime),
            'note': note or '',
        }
    con.close()
    return rows


def _save_day_adjustments(rows: list[dict]):
    _ensure_attendance_time_schema()
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    for row in rows:
        eid = int(row['employee_id'])
        day_txt = str(row['day'])
        paid = 1 if row.get('paid_leave') else 0
        units = row.get('absence_units')
        units = None if units in ('', None) else float(units)
        overtime = _safe_int(row.get('overtime_minutes'))
        note = str(row.get('note') or '')
        if (not paid) and (units in (None, 0.0)) and overtime <= 0 and not note:
            cur.execute("DELETE FROM attendance_day_adjustments WHERE employee_id = ? AND day = ?", (eid, day_txt))
            continue
        cur.execute("""
            INSERT INTO attendance_day_adjustments (employee_id, day, paid_leave, absence_units, overtime_minutes, note, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, day) DO UPDATE SET
                paid_leave=excluded.paid_leave,
                absence_units=excluded.absence_units,
                overtime_minutes=excluded.overtime_minutes,
                note=excluded.note,
                updated_at=excluded.updated_at
        """, (eid, day_txt, paid, units, overtime, note, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    con.commit()
    con.close()


def _move_day_adjustments(from_day: date, to_day: date, branch: str = ''):
    _ensure_attendance_time_schema()
    con = sqlite3.connect(_db_path())
    cur = con.cursor()
    if branch and branch != '(بدون فروع)':
        cur.execute("""
            SELECT a.employee_id, a.paid_leave, a.absence_units, a.overtime_minutes, a.note
            FROM attendance_day_adjustments a
            JOIN employees e ON e.id = a.employee_id
            WHERE a.day = ? AND e.branch = ?
        """, (from_day.isoformat(), branch))
    else:
        cur.execute("SELECT employee_id, paid_leave, absence_units, overtime_minutes, note FROM attendance_day_adjustments WHERE day = ?", (from_day.isoformat(),))
    rows = cur.fetchall()
    for eid, paid, units, overtime, note in rows:
        cur.execute("""
            INSERT INTO attendance_day_adjustments (employee_id, day, paid_leave, absence_units, overtime_minutes, note, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, day) DO UPDATE SET
                paid_leave=excluded.paid_leave,
                absence_units=excluded.absence_units,
                overtime_minutes=excluded.overtime_minutes,
                note=excluded.note,
                updated_at=excluded.updated_at
        """, (eid, to_day.isoformat(), paid, units, overtime, note, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        cur.execute("DELETE FROM attendance_day_adjustments WHERE employee_id = ? AND day = ?", (eid, from_day.isoformat()))
    con.commit()
    con.close()


def _parse_duration_hhmm(value: str | None) -> int:
    mins = _parse_hhmm(value)
    return max(0, mins or 0)


def _fmt_hours_minutes(mins: int) -> str:
    return _fmt_minutes(mins)


def _compute_absence_month(absence_entries: list[dict], paid_allowance: float = 4.0):
    remaining = float(paid_allowance)
    raw_units = 0.0
    paid_used = 0.0
    chargeable = 0.0
    for entry in sorted(absence_entries, key=lambda x: x.get('day', '')):
        units = float(entry.get('units') or 0)
        raw_units += units
        if units <= 0:
            continue
        forced_paid = bool(entry.get('paid_leave'))
        eligible_auto = units <= 1.0
        if (forced_paid or eligible_auto) and remaining > 0:
            cover = min(remaining, units)
            paid_used += cover
            chargeable += max(0.0, units - cover)
            remaining -= cover
        else:
            chargeable += units
    return {
        'raw_units': round(raw_units, 2),
        'paid_leave_used': round(paid_used, 2),
        'chargeable_units': round(chargeable, 2),
        'paid_leave_remaining': round(max(0.0, remaining), 2),
    }


def _load_attendance_month_rows(session_factory, month_key: str, branch: str = 'الكل'):
    first = date(int(str(month_key).split('-')[0]), int(str(month_key).split('-')[1]), 1)
    last = date(first.year, first.month, _month_days(first.year, first.month))
    with session_factory() as s:
        q = s.query(Employee).filter(Employee.is_active == True)
        if branch and branch not in ('الكل', '(بدون فرع)', '(بدون فروع)'):
            q = q.filter(Employee.branch == branch)
        emps = q.order_by(Employee.name).all()
        emp_ids = [e.id for e in emps]
        att_rows = s.query(Attendance).filter(Attendance.employee_id.in_(emp_ids), Attendance.day >= first, Attendance.day <= last).all() if emp_ids else []
    logs = _get_time_logs(emp_ids, first) if False else {}
    # month logs
    late_map, early_map = {}, {}
    if emp_ids:
        con = sqlite3.connect(_db_path())
        cur = con.cursor()
        placeholders = ','.join(['?'] * len(emp_ids))
        cur.execute(f"SELECT employee_id, coalesce(sum(late_minutes),0), coalesce(sum(early_leave_minutes),0) FROM attendance_time_logs WHERE employee_id IN ({placeholders}) AND day >= ? AND day <= ? GROUP BY employee_id", emp_ids + [first.isoformat(), last.isoformat()])
        for eid, late, early in cur.fetchall():
            late_map[int(eid)] = _safe_int(late)
            early_map[int(eid)] = _safe_int(early)
        con.close()
    adj_map = _get_day_adjustments_range(emp_ids, first, last)
    att_by_emp = {}
    for a in att_rows:
        att_by_emp.setdefault(a.employee_id, []).append(a)
    rows = []
    for e in emps:
        emp_att = att_by_emp.get(e.id, [])
        absent_entries = []
        raw_absent_days = 0
        overtime = 0
        for a in emp_att:
            key = (e.id, a.day.isoformat())
            adj = adj_map.get(key, {})
            overtime += _safe_int(adj.get('overtime_minutes'))
            if bool(a.absent):
                raw_absent_days += 1
                units = adj.get('absence_units')
                if units is None:
                    units = 1.0
                absent_entries.append({'day': a.day.isoformat(), 'units': float(units or 0), 'paid_leave': bool(adj.get('paid_leave'))})
        abs_sum = _compute_absence_month(absent_entries, paid_allowance=4.0)
        late = late_map.get(e.id, 0)
        early = early_map.get(e.id, 0)
        gross_time = late + early
        net_time = max(0, gross_time - overtime)
        day_salary = (float(getattr(e, 'salary', 0) or 0) / 30.0) if float(getattr(e, 'salary', 0) or 0) > 0 else 0.0
        minute_rate = (day_salary / 480.0) if day_salary > 0 else 0.0
        time_ded = round(minute_rate * net_time, 2)
        absence_ded = round(day_salary * abs_sum['chargeable_units'], 2)
        total_ded = round(time_ded + absence_ded, 2)
        present = max(0, _month_days(first.year, first.month) - raw_absent_days)
        impact_minutes = net_time + int(round(abs_sum['chargeable_units'] * 480.0))
        rows.append({
            'employee_id': e.id, 'code': e.code, 'name': e.name, 'branch': e.branch or '', 'salary': float(getattr(e, 'salary', 0) or 0),
            'present': present, 'absent_days': raw_absent_days,
            'absence_units': abs_sum['raw_units'], 'paid_leave_used': abs_sum['paid_leave_used'], 'chargeable_absence': abs_sum['chargeable_units'], 'paid_leave_remaining': abs_sum['paid_leave_remaining'],
            'late': late, 'early': early, 'overtime': overtime, 'gross_time': gross_time, 'net_time': net_time,
            'hours': round(net_time/60.0, 2), 'days_eq': round(net_time/480.0, 2),
            'time_ded': time_ded, 'absence_ded': absence_ded, 'ded': total_ded,
            'impact_minutes': impact_minutes,
        })
    rows.sort(key=lambda x: (-x['impact_minutes'], -x['chargeable_absence'], -x['net_time'], x['name']))
    return rows


class AttendanceDayAdjustmentsDialog(QDialog):
    def __init__(self, session_factory, current_user: str | None, day_value: date, branch: str = '', parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.current_user = current_user or 'system'
        self.day_value = day_value
        self.branch_value = branch or ''
        self.setWindowTitle('ضبط الغياب والإضافي')
        self.resize(1180, 680)
        _apply_light_theme(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(12,12,12,12)
        root.setSpacing(10)
        info = QLabel('اضبط من هنا الغياب المدفوع (بحد أقصى 4 أيام شهريًا)، نصف يوم، غياب مضاعف ×3، أو ساعات إضافية. هذه الشاشة لا تكسر الحضور الحالي بل تضيف ضبطًا تحليليًا فوقه.')
        info.setWordWrap(True)
        root.addWidget(info)
        top = QHBoxLayout()
        top.addWidget(QLabel('الفرع:'))
        self.branch = QComboBox(); self.branch.setMinimumWidth(240); top.addWidget(self.branch)
        top.addWidget(QLabel('التاريخ:'))
        self.day = QDateEdit(); self.day.setCalendarPopup(True); self.day.setDate(QDate(self.day_value.year, self.day_value.month, self.day_value.day)); top.addWidget(self.day)
        self.btn_load = QPushButton('تحميل')
        self.btn_save = QPushButton('حفظ الضبط')
        top.addStretch(1); top.addWidget(self.btn_load); top.addWidget(self.btn_save)
        root.addLayout(top)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['الكود','الاسم','الوظيفة','إجازة مدفوعة','معامل الغياب','إضافي (HH:MM)','ملاحظة'])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        root.addWidget(self.table, 1)
        self.btn_load.clicked.connect(self.load_data)
        self.btn_save.clicked.connect(self.save)
        self._reload_branches()
        self.load_data()

    def _reload_branches(self):
        self.branch.clear()
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        self.branch.addItems(branches or ['(بدون فروع)'])
        if self.branch_value:
            idx = self.branch.findText(self.branch_value)
            if idx >= 0:
                self.branch.setCurrentIndex(idx)

    def load_data(self):
        br = self.branch.currentText().strip()
        day_value = self.day.date().toPython()
        with self.session_factory() as s:
            q = s.query(Employee).filter(Employee.is_active == True)
            if br != '(بدون فروع)':
                q = q.filter(Employee.branch == br)
            emps = q.order_by(Employee.name).all()
            emp_ids = [e.id for e in emps]
            att = {}
            if emp_ids:
                for rec in s.query(Attendance).filter(Attendance.employee_id.in_(emp_ids), Attendance.day == day_value).all():
                    att[rec.employee_id] = rec
        adjs = _get_day_adjustments([e.id for e in emps], day_value)
        self.table.setRowCount(0)
        for e in emps:
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r,0,QTableWidgetItem(e.code))
            self.table.setItem(r,1,QTableWidgetItem(e.name))
            self.table.setItem(r,2,QTableWidgetItem(getattr(e,'job_title','') or ''))
            adj = adjs.get(e.id, {})
            rec = att.get(e.id)
            paid = QCheckBox(); paid.setChecked(bool(adj.get('paid_leave')))
            factor = QComboBox(); factor.addItems(['0','0.5','1','3'])
            default_units = adj.get('absence_units')
            if default_units is None:
                default_units = 1.0 if (rec is not None and bool(rec.absent)) else 0.0
            idx = factor.findText(str(int(default_units)) if float(default_units).is_integer() else str(default_units))
            if idx >= 0: factor.setCurrentIndex(idx)
            overtime = QLineEdit(_fmt_minutes(_safe_int(adj.get('overtime_minutes'))) if _safe_int(adj.get('overtime_minutes'))>0 else '00:00')
            note = QLineEdit(adj.get('note',''))
            self.table.setCellWidget(r,3,paid)
            self.table.setCellWidget(r,4,factor)
            self.table.setCellWidget(r,5,overtime)
            self.table.setCellWidget(r,6,note)
        self.table.resizeRowsToContents()

    def save(self):
        day_value = self.day.date().toPython()
        with self.session_factory() as s:
            code_map = {e.code: e.id for e in s.query(Employee).all()}
        rows = []
        for r in range(self.table.rowCount()):
            code = (self.table.item(r,0).text() if self.table.item(r,0) else '').strip()
            eid = code_map.get(code)
            if not eid:
                continue
            paid = bool(self.table.cellWidget(r,3).isChecked()) if isinstance(self.table.cellWidget(r,3), QCheckBox) else False
            factor = self.table.cellWidget(r,4).currentText().strip() if isinstance(self.table.cellWidget(r,4), QComboBox) else '0'
            overtime_txt = self.table.cellWidget(r,5).text().strip() if isinstance(self.table.cellWidget(r,5), QLineEdit) else '00:00'
            note = self.table.cellWidget(r,6).text().strip() if isinstance(self.table.cellWidget(r,6), QLineEdit) else ''
            if overtime_txt and _parse_hhmm(overtime_txt) is None:
                _msg(self, 'الضبط', f'صيغة الوقت الإضافي غير صحيحة للموظف: {code}', QMessageBox.Warning)
                return
            rows.append({'employee_id': eid, 'day': day_value.isoformat(), 'paid_leave': paid, 'absence_units': float(factor or 0), 'overtime_minutes': _parse_duration_hhmm(overtime_txt), 'note': note})
        _save_day_adjustments(rows)
        _write_audit(self.current_user, 'ATTENDANCE_DAY_ADJUSTMENTS_SAVE', day_value.strftime('%Y-%m'), self.branch.currentText().strip(), {'date': day_value.isoformat(), 'count': len(rows)})
        _msg(self, 'تم', 'تم حفظ ضبط الغياب والإضافي بنجاح.')


class AttendanceShiftRulesDialog(QDialog):
    def __init__(self, session_factory, current_user: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.current_user = current_user or 'system'
        self.setWindowTitle('مواعيد الدوام الرسمية')
        self.resize(1100, 650)
        _apply_light_theme(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(12,12,12,12)
        root.setSpacing(10)
        info = QLabel('حدد ميعاد الحضور والانصراف لكل موظف. إذا كان الانصراف بعد منتصف الليل فعّل خيار شيفت ليلي. صيغة الوقت: HH:MM مثل 10:00 أو 18:00')
        info.setWordWrap(True)
        root.addWidget(info)
        top = QHBoxLayout()
        top.addWidget(QLabel('الفرع:'))
        self.branch = QComboBox(); self.branch.setMinimumWidth(240); top.addWidget(self.branch)
        self.btn_load = QPushButton('تحميل')
        self.btn_apply_default = QPushButton('تطبيق 10:00 - 18:00')
        self.btn_save = QPushButton('حفظ المواعيد')
        top.addStretch(1); top.addWidget(self.btn_load); top.addWidget(self.btn_apply_default); top.addWidget(self.btn_save)
        root.addLayout(top)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['الكود', 'الاسم', 'الوظيفة', 'حضور رسمي', 'انصراف رسمي', 'شيفت ليلي'])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        root.addWidget(self.table, 1)
        self.btn_load.clicked.connect(self.load_data)
        self.btn_apply_default.clicked.connect(self.apply_default)
        self.btn_save.clicked.connect(self.save)
        self._reload_branches()
        self.load_data()

    def _reload_branches(self):
        self.branch.clear()
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        self.branch.addItems(branches or ['(بدون فروع)'])

    def load_data(self):
        br = self.branch.currentText().strip()
        with self.session_factory() as s:
            q = s.query(Employee).filter(Employee.is_active == True)
            if br != '(بدون فروع)':
                q = q.filter(Employee.branch == br)
            emps = q.order_by(Employee.name).all()
        rules = _get_shift_rules([e.id for e in emps])
        self.table.setRowCount(0)
        for e in emps:
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(e.code))
            self.table.setItem(r, 1, QTableWidgetItem(e.name))
            self.table.setItem(r, 2, QTableWidgetItem(getattr(e, 'job_title', '') or ''))
            rule = rules.get(e.id, {})
            inp_in = QLineEdit(rule.get('expected_in') or '10:00')
            inp_out = QLineEdit(rule.get('expected_out') or '18:00')
            night = QCheckBox(); night.setChecked(bool(rule.get('cross_midnight')))
            self.table.setCellWidget(r, 3, inp_in)
            self.table.setCellWidget(r, 4, inp_out)
            self.table.setCellWidget(r, 5, night)
        self.table.resizeRowsToContents()

    def apply_default(self):
        for r in range(self.table.rowCount()):
            i = self.table.cellWidget(r, 3); o = self.table.cellWidget(r, 4)
            if isinstance(i, QLineEdit):
                i.setText('10:00')
            if isinstance(o, QLineEdit):
                o.setText('18:00')

    def save(self):
        with self.session_factory() as s:
            code_map = {e.code: e.id for e in s.query(Employee).all()}
        rows = []
        for r in range(self.table.rowCount()):
            code = (self.table.item(r, 0).text() if self.table.item(r, 0) else '').strip()
            eid = code_map.get(code)
            if not eid:
                continue
            expected_in = self.table.cellWidget(r, 3).text().strip() if isinstance(self.table.cellWidget(r, 3), QLineEdit) else ''
            expected_out = self.table.cellWidget(r, 4).text().strip() if isinstance(self.table.cellWidget(r, 4), QLineEdit) else ''
            cross = bool(self.table.cellWidget(r, 5).isChecked()) if isinstance(self.table.cellWidget(r, 5), QCheckBox) else False
            if expected_in and _parse_hhmm(expected_in) is None:
                _msg(self, 'المواعيد', f'وقت حضور غير صحيح للموظف: {code}', QMessageBox.Warning)
                return
            if expected_out and _parse_hhmm(expected_out) is None:
                _msg(self, 'المواعيد', f'وقت انصراف غير صحيح للموظف: {code}', QMessageBox.Warning)
                return
            rows.append({'employee_id': eid, 'expected_in': expected_in, 'expected_out': expected_out, 'cross_midnight': cross})
        _save_shift_rules(rows)
        _write_audit(self.current_user, 'ATTENDANCE_SHIFT_RULES_SAVE', '', self.branch.currentText().strip(), {'count': len(rows)})
        _msg(self, 'تم', 'تم حفظ مواعيد الدوام بنجاح.')
def _parse_audit_details(details_text: str):
    txt = (details_text or "").strip()
    if not txt:
        return {}
    try:
        return json.loads(txt)
    except Exception:
        return {"summary": txt}


def _export_table_to_excel(parent: QWidget, table: QTableWidget, suggested_name: str):
    try:
        title = str(getattr(parent, 'windowTitle', lambda: '')() or '')
    except Exception:
        title = ''
    return unified_export_table_to_excel(parent, table, default_filename=suggested_name, sheet_name='Data', title=title)


def _export_table_to_pdf(parent: QWidget, table: QTableWidget, title: str, suggested_name: str):
    return unified_export_widget_to_pdf(parent, table, default_filename=suggested_name, title=title, subtitle_lines=[], prefer_table=True)


class DailyAttendanceEnterpriseWidget(QWidget):
    """تسجيل يومي + مواعيد دوام + تأخير/انصراف مبكر + تصحيح تاريخ + تدقيق."""
    def __init__(self, session_factory, current_user: str | None = None):
        super().__init__()
        self.session_factory = session_factory
        self.current_user = current_user or "system"
        _apply_light_theme(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("تسجيل الحضور اليومي")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:16px;font-weight:800;")
        root.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("الفرع:"))
        self.branch = QComboBox(); self.branch.setMinimumWidth(220)
        row.addWidget(self.branch)
        row.addWidget(QLabel("التاريخ:"))
        self.day = QDateEdit(); self.day.setCalendarPopup(True); self.day.setDate(QDate.currentDate())
        row.addWidget(self.day)
        self.btn_schedule = QPushButton("مواعيد الدوام")
        self.btn_load = QPushButton("تحميل")
        self.btn_all_present = QPushButton("الكل حاضر")
        self.btn_fill_actual = QPushButton("نسخ الرسمي إلى الفعلي")
        self.btn_adjustments = QPushButton("ضبط الغياب/الإضافي")
        self.btn_save = QPushButton("حفظ")
        row.addStretch(1)
        row.addWidget(self.btn_schedule)
        row.addWidget(self.btn_load)
        row.addWidget(self.btn_all_present)
        row.addWidget(self.btn_fill_actual)
        row.addWidget(self.btn_adjustments)
        row.addWidget(self.btn_save)
        root.addLayout(row)

        fix_box = QFrame()
        fix_box.setStyleSheet("QFrame{background:#F8FAFC;border:1px solid #DDE7F0;border-radius:10px;} QLabel{font-weight:700;}")
        fix_l = QHBoxLayout(fix_box)
        fix_l.addWidget(QLabel("تصحيح تاريخ مسجل بالخطأ:"))
        self.fix_from = QDateEdit(); self.fix_from.setCalendarPopup(True); self.fix_from.setDate(QDate.currentDate())
        self.fix_to = QDateEdit(); self.fix_to.setCalendarPopup(True); self.fix_to.setDate(QDate.currentDate())
        self.fix_branch = QComboBox(); self.fix_branch.setMinimumWidth(220)
        self.btn_fix = QPushButton("تنفيذ التصحيح")
        fix_l.addWidget(QLabel("من:")); fix_l.addWidget(self.fix_from)
        fix_l.addWidget(QLabel("إلى:")); fix_l.addWidget(self.fix_to)
        fix_l.addWidget(QLabel("الفرع:")); fix_l.addWidget(self.fix_branch)
        fix_l.addStretch(1); fix_l.addWidget(self.btn_fix)
        root.addWidget(fix_box)

        self.table = QTableWidget(0, 11)
        self.table.setHorizontalHeaderLabels(["الكود", "الاسم", "تاريخ التعيين", "حضور رسمي", "انصراف رسمي", "حضور فعلي", "انصراف فعلي", "تأخير", "انصراف مبكر", "حاضر", "غائب"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        root.addWidget(self.table, 1)

        note = QLabel("يمكن تعريف ميعاد الحضور والانصراف لكل موظف بالساعات. عند الحفظ يحسب النظام التأخير والانصراف المبكر، ويدعم الشيفت الليلي مثل 18:00 إلى 03:00 على نفس يوم العمل.")
        note.setWordWrap(True)
        root.addWidget(note)

        self.btn_schedule.clicked.connect(self.open_schedule_dialog)
        self.btn_load.clicked.connect(self.load_data)
        self.btn_all_present.clicked.connect(self.mark_all_present)
        self.btn_fill_actual.clicked.connect(self.fill_actual_from_expected)
        self.btn_adjustments.clicked.connect(self.open_adjustments_dialog)
        self.btn_save.clicked.connect(self.save)
        self.btn_fix.clicked.connect(self.correct_wrong_date)

        self.reload_branches()
        self.load_data()

    def open_schedule_dialog(self):
        dlg = AttendanceShiftRulesDialog(self.session_factory, self.current_user, self)
        dlg.exec()
        self.load_data()

    def open_adjustments_dialog(self):
        dlg = AttendanceDayAdjustmentsDialog(self.session_factory, self.current_user, self._selected_day(), self.branch.currentText().strip(), self)
        dlg.exec()
        self.load_data()

    def open_analytics(self):
        month_key = f"{int(self.year.value()):04d}-{int(self.month.value()):02d}"
        dlg = AttendanceAnalyticsDialog(self.session_factory, month_key, self.branch.currentText().strip(), self.current_user, self)
        dlg.exec()

    def reload_branches(self):
        self.branch.clear()
        self.fix_branch.clear()
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        if not branches:
            branches = ["(بدون فروع)"]
        self.branch.addItems(branches)
        self.fix_branch.addItems(branches)
        self.fix_branch.setCurrentIndex(self.branch.currentIndex())

    def _selected_day(self) -> date:
        qd = self.day.date()
        return date(qd.year(), qd.month(), qd.day())

    def _calc_row(self, r: int):
        exp_in = self.table.cellWidget(r, 3).text().strip() if isinstance(self.table.cellWidget(r, 3), QLineEdit) else ''
        exp_out = self.table.cellWidget(r, 4).text().strip() if isinstance(self.table.cellWidget(r, 4), QLineEdit) else ''
        act_in = self.table.cellWidget(r, 5).text().strip() if isinstance(self.table.cellWidget(r, 5), QLineEdit) else ''
        act_out = self.table.cellWidget(r, 6).text().strip() if isinstance(self.table.cellWidget(r, 6), QLineEdit) else ''
        cross = bool(self.table.cellWidget(r, 9).property('cross_midnight')) if self.table.cellWidget(r, 9) is not None else False
        late, early, _ = _compute_shift_metrics(exp_in, exp_out, act_in, act_out, cross)
        self.table.setItem(r, 7, QTableWidgetItem(_fmt_minutes(late) if late else '00:00'))
        self.table.setItem(r, 8, QTableWidgetItem(_fmt_minutes(early) if early else '00:00'))


    def _enforce_attendance_choice(self, r: int):
        try:
            cb_present = self.table.cellWidget(r, 9)
            cb_absent = self.table.cellWidget(r, 10)
            if not isinstance(cb_present, QCheckBox) or not isinstance(cb_absent, QCheckBox):
                return
            # never allow both checked or both unchecked
            if cb_present.isChecked() and cb_absent.isChecked():
                cb_absent.blockSignals(True)
                cb_absent.setChecked(False)
                cb_absent.blockSignals(False)
            elif (not cb_present.isChecked()) and (not cb_absent.isChecked()):
                cb_present.blockSignals(True)
                cb_present.setChecked(True)
                cb_present.blockSignals(False)
        except Exception:
            pass

    def _on_present_toggled(self, r: int, checked: bool):
        try:
            cb_absent = self.table.cellWidget(r, 10)
            if checked and isinstance(cb_absent, QCheckBox):
                cb_absent.blockSignals(True)
                cb_absent.setChecked(False)
                cb_absent.blockSignals(False)
            elif not checked:
                # ensure at least one selected
                cb_present = self.table.cellWidget(r, 9)
                cb_absent = self.table.cellWidget(r, 10)
                if isinstance(cb_present, QCheckBox) and isinstance(cb_absent, QCheckBox) and not cb_absent.isChecked():
                    cb_present.blockSignals(True)
                    cb_present.setChecked(True)
                    cb_present.blockSignals(False)
            self._enforce_attendance_choice(r)
        except Exception:
            pass

    def _on_absent_toggled(self, r: int, checked: bool):
        try:
            cb_present = self.table.cellWidget(r, 9)
            if checked and isinstance(cb_present, QCheckBox):
                cb_present.blockSignals(True)
                cb_present.setChecked(False)
                cb_present.blockSignals(False)
            elif not checked:
                cb_present = self.table.cellWidget(r, 9)
                cb_absent = self.table.cellWidget(r, 10)
                if isinstance(cb_present, QCheckBox) and isinstance(cb_absent, QCheckBox) and not cb_present.isChecked():
                    cb_absent.blockSignals(True)
                    cb_absent.setChecked(True)
                    cb_absent.blockSignals(False)
            self._enforce_attendance_choice(r)
        except Exception:
            pass

    def load_data(self):
        _ensure_attendance_time_schema()
        br = self.branch.currentText().strip()
        day = self._selected_day()
        with self.session_factory() as s:
            q = s.query(Employee).filter(Employee.is_active == True)
            if br != "(بدون فروع)":
                q = q.filter(Employee.branch == br)
            emps = q.order_by(Employee.name).all()
            emp_ids = [e.id for e in emps]
            existing = {}
            if emp_ids:
                rows = s.query(Attendance).filter(Attendance.day == day, Attendance.employee_id.in_(emp_ids)).all()
                for rec in rows:
                    existing[rec.employee_id] = rec
        rules = _get_shift_rules(emp_ids)
        logs = _get_time_logs(emp_ids, day)
        self.table.setRowCount(0)
        for e in emps:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(e.code))
            self.table.setItem(r, 1, QTableWidgetItem(e.name))
            self.table.setItem(r, 2, QTableWidgetItem(e.hire_date.strftime('%Y-%m-%d') if getattr(e, 'hire_date', None) else ""))
            rule = rules.get(e.id, {})
            log = logs.get(e.id, {})
            exp_in = QLineEdit(log.get('expected_in') or rule.get('expected_in') or '10:00')
            exp_out = QLineEdit(log.get('expected_out') or rule.get('expected_out') or '18:00')
            act_in = QLineEdit(log.get('actual_in') or rule.get('expected_in') or '10:00')
            act_out = QLineEdit(log.get('actual_out') or rule.get('expected_out') or '18:00')
            rec = existing.get(e.id)
            is_cross = bool(log.get('cross_midnight') if log else rule.get('cross_midnight'))
            cb_present = QCheckBox(); cb_absent = QCheckBox()
            cb_present.setProperty('cross_midnight', is_cross)
            cb_absent.setProperty('cross_midnight', is_cross)
            row_group = QButtonGroup(self.table)
            row_group.setExclusive(True)
            row_group.addButton(cb_present)
            row_group.addButton(cb_absent)
            cb_present.stateChanged.connect(lambda _st, rr=r, w=cb_present: self._on_present_toggled(rr, w.isChecked()))
            cb_absent.stateChanged.connect(lambda _st, rr=r, w=cb_absent: self._on_absent_toggled(rr, w.isChecked()))
            if rec is None:
                cb_present.setChecked(True)
                cb_absent.setChecked(False)
            else:
                cb_absent.setChecked(bool(rec.absent))
                cb_present.setChecked(not bool(rec.absent))
            self._enforce_attendance_choice(r)
            for c,w in [(3,exp_in),(4,exp_out),(5,act_in),(6,act_out),(9,cb_present),(10,cb_absent)]:
                self.table.setCellWidget(r, c, w)
            self._calc_row(r)
            for c in (3,4,5,6):
                w = self.table.cellWidget(r, c)
                if isinstance(w, QLineEdit):
                    w.editingFinished.connect(lambda rr=r: self._calc_row(rr))
        self.table.resizeRowsToContents()

    def mark_all_present(self):
        for r in range(self.table.rowCount()):
            cb_present = self.table.cellWidget(r, 9)
            cb_absent = self.table.cellWidget(r, 10)
            if isinstance(cb_present, QCheckBox):
                cb_present.setChecked(True)
            if isinstance(cb_absent, QCheckBox):
                cb_absent.setChecked(False)
            self._enforce_attendance_choice(r)

    def fill_actual_from_expected(self):
        for r in range(self.table.rowCount()):
            exp_in = self.table.cellWidget(r, 3)
            exp_out = self.table.cellWidget(r, 4)
            act_in = self.table.cellWidget(r, 5)
            act_out = self.table.cellWidget(r, 6)
            if isinstance(exp_in, QLineEdit) and isinstance(act_in, QLineEdit):
                act_in.setText(exp_in.text())
            if isinstance(exp_out, QLineEdit) and isinstance(act_out, QLineEdit):
                act_out.setText(exp_out.text())
            self._calc_row(r)

    def save(self):
        br = self.branch.currentText().strip()
        day = self._selected_day()
        time_rows = []
        with self.session_factory() as s:
            codes = [self.table.item(r, 0).text().strip() for r in range(self.table.rowCount())]
            emps = {e.code: e for e in s.query(Employee).filter(Employee.code.in_(codes)).all()}
            entries = []
            for r in range(self.table.rowCount()):
                code = self.table.item(r, 0).text().strip()
                emp = emps.get(code)
                if not emp:
                    continue
                ok, msg = _validate_attendance_date(day, getattr(emp, 'hire_date', None))
                if not ok:
                    _msg(self, 'الحضور', f'{emp.name}: {msg}', QMessageBox.Warning)
                    return
                exp_in = self.table.cellWidget(r, 3).text().strip() if isinstance(self.table.cellWidget(r, 3), QLineEdit) else ''
                exp_out = self.table.cellWidget(r, 4).text().strip() if isinstance(self.table.cellWidget(r, 4), QLineEdit) else ''
                act_in = self.table.cellWidget(r, 5).text().strip() if isinstance(self.table.cellWidget(r, 5), QLineEdit) else ''
                act_out = self.table.cellWidget(r, 6).text().strip() if isinstance(self.table.cellWidget(r, 6), QLineEdit) else ''
                if _parse_hhmm(exp_in) is None or _parse_hhmm(exp_out) is None:
                    _msg(self, 'الحضور', f'{emp.name}: صيغة الميعاد الرسمي غير صحيحة. استخدم HH:MM', QMessageBox.Warning)
                    return
                present = bool(self.table.cellWidget(r, 9).isChecked())
                absent = bool(self.table.cellWidget(r, 10).isChecked())
                if present == absent:
                    _msg(self, 'الحضور', f'{emp.name}: يجب اختيار حالة واحدة فقط: حاضر أو غائب.', QMessageBox.Warning)
                    return
                is_absent = bool(absent and not present)
                entries.append((emp.id, emp.name, is_absent))
                cross = bool(self.table.cellWidget(r, 9).property('cross_midnight'))
                late, early, shift_minutes = (0,0,0)
                if not is_absent and _parse_hhmm(act_in) is not None and _parse_hhmm(act_out) is not None:
                    late, early, shift_minutes = _compute_shift_metrics(exp_in, exp_out, act_in, act_out, cross)
                effective_mins = late + early
                estimated = 0.0
                if shift_minutes > 0 and float(getattr(emp, 'salary', 0) or 0) > 0:
                    estimated = round(((float(emp.salary) / 30.0) / shift_minutes) * effective_mins, 2)
                time_rows.append({'employee_id': emp.id, 'day': day.isoformat(), 'expected_in': exp_in, 'expected_out': exp_out, 'actual_in': None if is_absent else act_in, 'actual_out': None if is_absent else act_out, 'cross_midnight': cross, 'late_minutes': late, 'early_leave_minutes': early, 'shift_minutes': shift_minutes, 'estimated_deduction': estimated})
            existing = {a.employee_id: a for a in s.query(Attendance).filter(Attendance.day == day, Attendance.employee_id.in_([eid for eid,_,_ in entries])).all()}
            affected = []
            for eid, name, is_absent in entries:
                rec = existing.get(eid)
                action = 'update'
                old_absent = None if rec is None else bool(rec.absent)
                if rec is None:
                    rec = Attendance(employee_id=eid, day=day, absent=is_absent)
                    action = 'insert'
                    s.add(rec)
                else:
                    rec.absent = is_absent
                tr = next((x for x in time_rows if x['employee_id'] == eid), None)
                rec.late_minutes = _safe_int(tr.get('late_minutes') if tr else 0)
                if not is_absent:
                    rec.check_in = _safe_hhmm(tr.get('actual_in') if tr else '') or 'P'
                    rec.check_out = _safe_hhmm(tr.get('actual_out') if tr else '') or 'P'
                else:
                    rec.check_in = None
                    rec.check_out = None
                affected.append({'employee_id': eid, 'employee_name': name, 'action': action, 'old_absent': old_absent, 'new_absent': is_absent, 'late_minutes': rec.late_minutes})
            s.commit()
        _save_time_logs(time_rows)
        _write_audit(self.current_user, 'ATTENDANCE_DAILY_SAVE', day.strftime('%Y-%m'), br, {'screen': 'daily_attendance', 'date': day.isoformat(), 'branch': br, 'count': len(affected), 'employees': affected})
        _msg(self, 'تم', f'تم حفظ حضور يوم {day.isoformat()} للفرع: {br}.')

    def correct_wrong_date(self):
        br = self.fix_branch.currentText().strip()
        from_day = self.fix_from.date().toPython()
        to_day = self.fix_to.date().toPython()
        if from_day == to_day:
            _msg(self, 'تصحيح', 'اختر تاريخين مختلفين.', QMessageBox.Warning)
            return
        ok, msg = _validate_attendance_date(to_day)
        if not ok:
            _msg(self, 'تصحيح', msg, QMessageBox.Warning)
            return
        moved = 0
        deleted = 0
        with self.session_factory() as s:
            q = s.query(Attendance).join(Employee, Employee.id == Attendance.employee_id).filter(Attendance.day == from_day)
            if br != '(بدون فروع)':
                q = q.filter(Employee.branch == br)
            rows = q.all()
            for rec in rows:
                emp = rec.employee
                ok, msg = _validate_attendance_date(to_day, getattr(emp, 'hire_date', None))
                if not ok:
                    continue
                existing = s.query(Attendance).filter(Attendance.employee_id == rec.employee_id, Attendance.day == to_day).one_or_none()
                if existing:
                    existing.absent = rec.absent
                    existing.check_in = rec.check_in
                    existing.check_out = rec.check_out
                    existing.late_minutes = rec.late_minutes
                    s.delete(rec)
                    deleted += 1
                else:
                    rec.day = to_day
                    moved += 1
            s.commit()
        _move_time_logs(from_day, to_day, br)
        _move_day_adjustments(from_day, to_day, br)
        total = moved + deleted
        _write_audit(self.current_user, 'ATTENDANCE_DATE_FIX', to_day.strftime('%Y-%m'), br, {'screen': 'daily_attendance', 'from_date': from_day.isoformat(), 'to_date': to_day.isoformat(), 'branch': br, 'moved': moved, 'merged_deleted_old': deleted, 'total_affected': total})
        self.load_data()
        _msg(self, 'تم', f'تم تصحيح {total} سجل حضور من {from_day} إلى {to_day}.')


class AttendanceCalendarWidget(QWidget):
    def __init__(self, session_factory, current_user: str | None = None):
        super().__init__()
        self.session_factory = session_factory
        self.current_user = current_user or "system"
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        title = QLabel("تقويم الحضور الشهري")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:16px;font-weight:800;")
        root.addWidget(title)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("الفرع:"))
        self.branch = QComboBox(); self.branch.setMinimumWidth(240); controls.addWidget(self.branch)
        controls.addWidget(QLabel("السنة:"))
        self.year = QSpinBox(); self.year.setRange(2020, 2100); self.year.setValue(date.today().year); controls.addWidget(self.year)
        controls.addWidget(QLabel("الشهر:"))
        self.month = QSpinBox(); self.month.setRange(1,12); self.month.setValue(date.today().month); controls.addWidget(self.month)
        self.btn_load = QPushButton("تحميل")
        self.btn_mark_all = QPushButton("الكل حاضر")
        self.btn_save = QPushButton("حفظ الشهر")
        controls.addStretch(1); controls.addWidget(self.btn_load); controls.addWidget(self.btn_mark_all); controls.addWidget(self.btn_save)
        root.addLayout(controls)
        self.table = QTableWidget(0,1)
        self.table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        root.addWidget(self.table, 1)
        hint = QLabel("القيم: ✔ حاضر — ✖ غائب. الحفظ يسجل Audit Log ويمنع الشهور المستقبلية أو الأيام قبل التعيين.")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.btn_load.clicked.connect(self.load_month)
        self.btn_mark_all.clicked.connect(self.mark_all_present)
        self.btn_save.clicked.connect(self.save_month)
        self.reload_branches(); self.load_month()

    def reload_branches(self):
        self.branch.clear()
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        if not branches:
            branches = ["(بدون فروع)"]
        self.branch.addItems(branches)

    def load_month(self):
        br = self.branch.currentText().strip()
        y = int(self.year.value())
        m = int(self.month.value())
        days = _month_days(y, m)
        with self.session_factory() as s:
            q = s.query(Employee).filter(Employee.is_active == True)
            if br != "(بدون فروع)":
                q = q.filter(Employee.branch == br)
            emps = q.order_by(Employee.name).all()
            emp_ids = [e.id for e in emps]
            recs = {}
            if emp_ids:
                first = date(y,m,1); last = date(y,m,days)
                rows = s.query(Attendance).filter(Attendance.employee_id.in_(emp_ids), Attendance.day >= first, Attendance.day <= last).all()
                for r in rows:
                    recs[(r.employee_id, r.day.day)] = r
        self.table.clear()
        self.table.setColumnCount(3 + days)
        self.table.setHorizontalHeaderLabels(["الكود", "الاسم", "تاريخ التعيين"] + [str(d) for d in range(1, days+1)])
        self.table.setRowCount(0)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setDefaultSectionSize(36)
        for e in emps:
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r,0,QTableWidgetItem(e.code)); self.table.setItem(r,1,QTableWidgetItem(e.name)); self.table.setItem(r,2,QTableWidgetItem(e.hire_date.strftime('%Y-%m-%d') if getattr(e,'hire_date',None) else ''))
            for c in range(3):
                self.table.item(r,c).setFlags(self.table.item(r,c).flags() & ~Qt.ItemIsEditable)
            for d in range(1, days+1):
                rec = recs.get((e.id, d))
                it = QTableWidgetItem('✖' if (rec and rec.absent) else '✔')
                it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, 2+d, it)
        self.table.resizeRowsToContents()

    def mark_all_present(self):
        for r in range(self.table.rowCount()):
            for c in range(3, self.table.columnCount()):
                it = self.table.item(r, c)
                if it:
                    it.setText('✔')
                    it.setTextAlignment(Qt.AlignCenter)

    def save_month(self):
        br = self.branch.currentText().strip(); y = int(self.year.value()); m = int(self.month.value()); days = _month_days(y,m)
        if date(y, m, min(days, date.today().day)) > date.today() and (y > date.today().year or (y == date.today().year and m > date.today().month)):
            _msg(self, 'الحضور', 'لا يمكن حفظ شهر مستقبلي.', QMessageBox.Warning)
            return
        rows_data = []
        for r in range(self.table.rowCount()):
            code = self.table.item(r,0).text().strip()
            vals = [(self.table.item(r,2+d).text().strip() if self.table.item(r,2+d) else '') for d in range(1, days+1)]
            rows_data.append((code, vals))
        affected = 0
        with self.session_factory() as s:
            codes = [c for c,_ in rows_data]
            emps = {e.code: e for e in s.query(Employee).filter(Employee.code.in_(codes)).all()}
            emp_ids = [e.id for e in emps.values()]
            first = date(y,m,1); last = date(y,m,days)
            ex_map = {}
            if emp_ids:
                existing = s.query(Attendance).filter(Attendance.employee_id.in_(emp_ids), Attendance.day >= first, Attendance.day <= last).all()
                ex_map = {(a.employee_id, a.day.day): a for a in existing}
            for code, vals in rows_data:
                emp = emps.get(code)
                if not emp:
                    continue
                for d, val in enumerate(vals, start=1):
                    day_dt = date(y,m,d)
                    ok, _ = _validate_attendance_date(day_dt, getattr(emp,'hire_date',None))
                    if not ok:
                        continue
                    is_absent = (val == '✖')
                    rec = ex_map.get((emp.id, d))
                    if rec is None:
                        rec = Attendance(employee_id=emp.id, day=day_dt, absent=is_absent)
                        s.add(rec)
                        ex_map[(emp.id, d)] = rec
                    else:
                        rec.absent = is_absent
                    if not is_absent:
                        rec.check_in = rec.check_in or 'P'; rec.check_out = rec.check_out or 'P'
                    else:
                        rec.check_in = None; rec.check_out = None
                    affected += 1
            s.commit()
        _write_audit(self.current_user, 'ATTENDANCE_MONTH_SAVE', f'{y:04d}-{m:02d}', br, {
            'screen': 'attendance_calendar', 'month': f'{y:04d}-{m:02d}', 'branch': br, 'affected_cells': affected
        })
        _msg(self, 'تم', f'تم حفظ تقويم الحضور لشهر {m}/{y} — الفرع: {br}.')


class BranchAttendanceReportWidget(QWidget):
    def __init__(self, session_factory, current_user: str | None = None):
        super().__init__()
        self.session_factory = session_factory
        self.current_user = current_user or 'system'
        _apply_light_theme(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(12,12,12,12); root.setSpacing(10)
        title = QLabel('تقرير الحضور — حسب الفرع'); title.setAlignment(Qt.AlignCenter); title.setStyleSheet('font-size:16px;font-weight:800;')
        root.addWidget(title)
        controls = QHBoxLayout()
        controls.addWidget(QLabel('الفرع:'))
        self.branch = QComboBox(); self.branch.setMinimumWidth(240); controls.addWidget(self.branch)
        controls.addWidget(QLabel('السنة:'))
        self.year = QSpinBox(); self.year.setRange(2020,2100); self.year.setValue(date.today().year); controls.addWidget(self.year)
        controls.addWidget(QLabel('الشهر:'))
        self.month = QSpinBox(); self.month.setRange(1,12); self.month.setValue(date.today().month); controls.addWidget(self.month)
        self.btn_load = QPushButton('تحميل التقرير'); self.btn_export = QPushButton('تصدير Excel'); self.btn_pdf = QPushButton('تصدير PDF'); self.btn_analytics = QPushButton('تحليل الحضور')
        controls.addStretch(1); controls.addWidget(self.btn_load); controls.addWidget(self.btn_export); controls.addWidget(self.btn_pdf); controls.addWidget(self.btn_analytics)
        root.addLayout(controls)
        self.table = QTableWidget(0,15)
        self.table.setHorizontalHeaderLabels(['الكود','الاسم','الفرع','أيام حضور','أيام غياب','غياب فعلي','غياب مدفوع','غياب قابل للخصم','دقائق تأخير','دقائق انصراف مبكر','إضافي','صافي الوقت','ساعات','خصم غياب','خصم إجمالي'])
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        root.addWidget(self.table,1)
        self.btn_load.clicked.connect(self.load_report)
        self.btn_export.clicked.connect(lambda: _export_table_to_excel(self, self.table, 'attendance_report_detailed.xlsx'))
        self.btn_pdf.clicked.connect(lambda: _export_table_to_pdf(self, self.table, 'تقرير الحضور التفصيلي', 'attendance_report_detailed.pdf'))
        self.btn_analytics.clicked.connect(self.open_analytics)
        self.reload_branches(); self.load_report()

    def reload_branches(self):
        self.branch.clear()
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        if not branches:
            branches = ['(بدون فروع)']
        self.branch.addItems(branches)

    def load_report(self):
        _ensure_attendance_time_schema()
        month_key = f"{int(self.year.value()):04d}-{int(self.month.value()):02d}"
        br = self.branch.currentText().strip()
        rows = _load_attendance_month_rows(self.session_factory, month_key, br)
        self.table.setRowCount(0)
        for r in rows:
            vals = [r['code'], r['name'], r['branch'], r['present'], r['absent_days'], f"{r['absence_units']:.2f}", f"{r['paid_leave_used']:.2f}", f"{r['chargeable_absence']:.2f}", r['late'], r['early'], _fmt_minutes(r['overtime']), _fmt_minutes(r['net_time']), f"{r['hours']:.2f}", _fmt_money(r['absence_ded']), _fmt_money(r['ded'])]
            rr = self.table.rowCount(); self.table.insertRow(rr)
            for c, val in enumerate(vals):
                self.table.setItem(rr, c, QTableWidgetItem(str(val)))
        self.table.resizeRowsToContents()

    def open_analytics(self):
        month_key = f"{int(self.year.value()):04d}-{int(self.month.value()):02d}"
        branch = self.branch.currentText().strip()
        dlg = AttendanceAnalyticsDialog(self.session_factory, month_key, branch, self.current_user, self)
        dlg.exec()


class AttendanceAnalyticsDialog(QDialog, _ChartMixin):
    def __init__(self, session_factory, month: str, branch: str = 'الكل', current_user: str | None = None, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.current_user = current_user or 'system'
        self.month = month or date.today().strftime('%Y-%m')
        self.branch = branch or 'الكل'
        self.setWindowTitle('تحليل الحضور والانصراف')
        self.resize(1360, 860)
        _apply_light_theme(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel('تحليل الحضور والانصراف')
        title.setStyleSheet('font-size:18px;font-weight:800;')
        header.addWidget(title)
        header.addStretch(1)
        self.btn_xlsx = QPushButton('تصدير Excel')
        self.btn_pdf = QPushButton('تصدير PDF')
        header.addWidget(self.btn_xlsx)
        header.addWidget(self.btn_pdf)
        root.addLayout(header)

        self.lbl_summary = QLabel('جارِ التحليل...')
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setStyleSheet('background:#FFFFFF;border:1px solid #DBE3EE;border-radius:12px;padding:10px 12px;font-size:13px;font-weight:600;color:#0F172A;')
        root.addWidget(self.lbl_summary)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.tab_summary = QWidget(); s1 = QVBoxLayout(self.tab_summary)
        self.kpi_grid = QGridLayout(); self.kpi_labels = {}
        for idx, key in enumerate([('إجمالي التأخير', 'late'), ('إجمالي الانصراف المبكر', 'early'), ('ساعات إضافية', 'ot'), ('غياب قابل للخصم', 'abs'), ('صافي الوقت', 'total'), ('خصم تقديري', 'ded')]):
            frame = QFrame(); frame.setStyleSheet('QFrame{background:#FFFFFF;border:1px solid #E5E7EB;border-radius:12px;}')
            lay = QVBoxLayout(frame); lay.setContentsMargins(10, 8, 10, 8)
            t = QLabel(key[0]); t.setStyleSheet('color:#64748B;font-size:12px;')
            v = QLabel('-'); v.setStyleSheet('font-size:18px;font-weight:800;color:#0F172A;'); v.setWordWrap(True)
            lay.addWidget(t); lay.addWidget(v); self.kpi_labels[key[1]] = v
            self.kpi_grid.addWidget(frame, 0, idx)
        s1.addLayout(self.kpi_grid)
        self.lbl_branch_chart = QLabel(); self.lbl_branch_chart.setMinimumHeight(360); self.lbl_branch_chart.setAlignment(Qt.AlignCenter); self.lbl_branch_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        s1.addWidget(self.lbl_branch_chart, 1)
        s1.addWidget(QLabel('ملخص الفروع'))
        self.tbl_branch = QTableWidget(0, 11)
        self.tbl_branch.setHorizontalHeaderLabels(['الفرع', 'عدد الموظفين', 'أيام حضور', 'أيام غياب', 'غياب مدفوع', 'غياب قابل للخصم', 'دقائق تأخير', 'دقائق انصراف مبكر', 'إضافي', 'صافي الوقت', 'خصم تقديري'])
        self.tbl_branch.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_branch.setEditTriggers(QAbstractItemView.NoEditTriggers)
        s1.addWidget(self.tbl_branch, 1)
        self.tabs.addTab(self.tab_summary, 'الملخص الحالي')

        self.tab_top = QWidget(); s2 = QVBoxLayout(self.tab_top)
        top_charts = QHBoxLayout()
        self.lbl_top_abs_chart = QLabel(); self.lbl_top_abs_chart.setMinimumHeight(330); self.lbl_top_abs_chart.setAlignment(Qt.AlignCenter); self.lbl_top_abs_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.lbl_top_late_chart = QLabel(); self.lbl_top_late_chart.setMinimumHeight(330); self.lbl_top_late_chart.setAlignment(Qt.AlignCenter); self.lbl_top_late_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.lbl_top_early_chart = QLabel(); self.lbl_top_early_chart.setMinimumHeight(330); self.lbl_top_early_chart.setAlignment(Qt.AlignCenter); self.lbl_top_early_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        top_charts.addWidget(self.lbl_top_abs_chart, 1)
        top_charts.addWidget(self.lbl_top_late_chart, 1)
        top_charts.addWidget(self.lbl_top_early_chart, 1)
        s2.addLayout(top_charts, 1)
        self.tbl_top = QTableWidget(0, 13)
        self.tbl_top.setHorizontalHeaderLabels(['الترتيب', 'الموظف', 'الفرع', 'أيام حضور', 'أيام غياب', 'غياب فعلي', 'غياب مدفوع', 'غياب قابل للخصم', 'دقائق تأخير', 'دقائق انصراف مبكر', 'إضافي', 'صافي الوقت', 'خصم تقديري'])
        self.tbl_top.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_top.setEditTriggers(QAbstractItemView.NoEditTriggers)
        s2.addWidget(self.tbl_top, 1)
        self.tabs.addTab(self.tab_top, 'الأكثر تأثيرًا')

        self.tab_all = QWidget(); s3 = QVBoxLayout(self.tab_all)
        self.lbl_all_chart = QLabel(); self.lbl_all_chart.setMinimumHeight(420); self.lbl_all_chart.setAlignment(Qt.AlignCenter); self.lbl_all_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        s3.addWidget(self.lbl_all_chart, 1)
        self.tbl_all = QTableWidget(0, 14)
        self.tbl_all.setHorizontalHeaderLabels(['الترتيب', 'الموظف', 'الفرع', 'أيام حضور', 'أيام غياب', 'غياب فعلي', 'غياب مدفوع', 'غياب قابل للخصم', 'دقائق تأخير', 'دقائق انصراف مبكر', 'إضافي', 'صافي الوقت', 'ساعات', 'خصم إجمالي'])
        self.tbl_all.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_all.setEditTriggers(QAbstractItemView.NoEditTriggers)
        s3.addWidget(self.tbl_all, 1)
        self.tabs.addTab(self.tab_all, 'كل الموظفين')

        self.tab_cmp = QWidget(); s4 = QVBoxLayout(self.tab_cmp)
        filters = QHBoxLayout()
        filters.addWidget(QLabel('شهر المقارنة الأساسي:'))
        self.cmb_m1 = QComboBox(); filters.addWidget(self.cmb_m1)
        filters.addWidget(QLabel('مقارنة مع شهر:'))
        self.cmb_m2 = QComboBox(); filters.addWidget(self.cmb_m2)
        filters.addWidget(QLabel('الفرع داخل المقارنة:'))
        self.cmb_branch = QComboBox(); filters.addWidget(self.cmb_branch)
        self.btn_cmp = QPushButton('تحديث المقارنة'); filters.addWidget(self.btn_cmp)
        filters.addStretch(1)
        s4.addLayout(filters)
        self.cmp_kpi = QLabel('-'); self.cmp_kpi.setWordWrap(True); self.cmp_kpi.setStyleSheet('background:#FFFFFF;border:1px solid #DBE3EE;border-radius:12px;padding:10px 12px;font-size:13px;font-weight:600;color:#0F172A;')
        s4.addWidget(self.cmp_kpi)
        self.lbl_cmp_branch_chart = QLabel(); self.lbl_cmp_branch_chart.setMinimumHeight(320); self.lbl_cmp_branch_chart.setAlignment(Qt.AlignCenter); self.lbl_cmp_branch_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        s4.addWidget(self.lbl_cmp_branch_chart, 1)
        self.tbl_cmp_branch = QTableWidget(0, 9)
        self.tbl_cmp_branch.setHorizontalHeaderLabels(['الفرع', 'غياب قابل للخصم الأساسي', 'غياب قابل للخصم المقارنة', 'صافي الوقت الأساسي', 'صافي الوقت المقارنة', 'فرق الوقت', '% معدل التغير', 'خصم أساسي', 'خصم مقارنة'])
        self.tbl_cmp_branch.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_cmp_branch.setEditTriggers(QAbstractItemView.NoEditTriggers)
        s4.addWidget(self.tbl_cmp_branch, 1)
        self.lbl_cmp_emp_chart = QLabel(); self.lbl_cmp_emp_chart.setMinimumHeight(320); self.lbl_cmp_emp_chart.setAlignment(Qt.AlignCenter); self.lbl_cmp_emp_chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        s4.addWidget(self.lbl_cmp_emp_chart, 1)
        self.tbl_cmp_emp = QTableWidget(0, 10)
        self.tbl_cmp_emp.setHorizontalHeaderLabels(['الترتيب', 'الموظف', 'الفرع', 'غياب قابل للخصم الأساسي', 'غياب قابل للخصم المقارنة', 'صافي الوقت الأساسي', 'صافي الوقت المقارنة', 'فرق الوقت', '% معدل التغير', 'خصم أساسي'])
        self.tbl_cmp_emp.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_cmp_emp.setEditTriggers(QAbstractItemView.NoEditTriggers)
        s4.addWidget(self.tbl_cmp_emp, 1)
        self.tabs.addTab(self.tab_cmp, 'مقارنة الشهور')

        self.btn_xlsx.clicked.connect(self.export_excel)
        self.btn_pdf.clicked.connect(self.export_pdf)
        self.btn_cmp.clicked.connect(self.refresh_compare)
        self._reload_months_and_branches()
        self.refresh()

    def _month_range(self, month_key: str):
        y, m = [int(x) for x in str(month_key).split('-', 1)]
        last = _month_days(y, m)
        return date(y, m, 1), date(y, m, last)

    def _reload_months_and_branches(self):
        months = []
        try:
            con = sqlite3.connect(_db_path()); cur = con.cursor()
            cur.execute("SELECT DISTINCT substr(day,1,7) m FROM attendance WHERE day IS NOT NULL AND trim(day)<>'' ORDER BY m DESC")
            months = [r[0] for r in cur.fetchall() if r and r[0]]
            con.close()
        except Exception:
            months = []
        if not months:
            months = [self.month]
        for cmb in (self.cmb_m1, self.cmb_m2):
            cmb.clear(); cmb.addItems(months)
        ix = self.cmb_m1.findText(self.month)
        if ix >= 0: self.cmb_m1.setCurrentIndex(ix)
        ix2 = self.cmb_m2.findText(months[1] if len(months) > 1 else months[0])
        if ix2 >= 0: self.cmb_m2.setCurrentIndex(ix2)
        self.cmb_branch.clear(); self.cmb_branch.addItem('الكل')
        with self.session_factory() as s:
            branches = [b for (b,) in s.query(Employee.branch).distinct().order_by(Employee.branch).all() if b]
        self.cmb_branch.addItems(branches)
        if self.branch and self.branch != '(بدون فروع)':
            idx = self.cmb_branch.findText(self.branch)
            if idx >= 0: self.cmb_branch.setCurrentIndex(idx)

    def _load_month_employee_rows(self, month_key: str, branch: str = 'الكل'):
        return _load_attendance_month_rows(self.session_factory, month_key, branch)

    def _fmt_chart_days(self, minutes_value: float) -> str:
        days = float(minutes_value or 0) / 480.0
        if days >= 1:
            return f"{days:.1f} يوم"
        hours = float(minutes_value or 0) / 60.0
        return f"{hours:.1f} س"

    def _fmt_chart_hours(self, minutes_value: float) -> str:
        hours = float(minutes_value or 0) / 60.0
        if abs(hours) >= 1:
            return f"{hours:.1f} س"
        return f"{int(round(minutes_value or 0))} د"

    def refresh(self):
        rows = self._load_month_employee_rows(self.month, self.branch)
        total_late = sum(r['late'] for r in rows)
        total_early = sum(r['early'] for r in rows)
        total_ot = sum(r['overtime'] for r in rows)
        total_total = sum(r['net_time'] for r in rows)
        total_abs_charge = sum(r['chargeable_absence'] for r in rows)
        total_ded = sum(r['ded'] for r in rows)
        worst = rows[0] if rows else None
        self.kpi_labels['late'].setText(_fmt_minutes(total_late))
        self.kpi_labels['early'].setText(_fmt_minutes(total_early))
        self.kpi_labels['ot'].setText(_fmt_minutes(total_ot))
        self.kpi_labels['abs'].setText(f"{total_abs_charge:.2f} يوم")
        self.kpi_labels['total'].setText(_fmt_minutes(total_total))
        self.kpi_labels['ded'].setText(_fmt_money(total_ded))
        worst_txt = f"{worst['name']} — {worst['chargeable_absence']:.2f} يوم + {_fmt_minutes(worst['net_time'])}" if worst else '—'
        self.lbl_summary.setText(f"الشهر الحالي: {self.month} — الفرع: {self.branch or 'الكل'} — إجمالي التأخير: {_fmt_minutes(total_late)} — إجمالي الانصراف المبكر: {_fmt_minutes(total_early)} — ساعات إضافية: {_fmt_minutes(total_ot)} — غياب قابل للخصم: {total_abs_charge:.2f} يوم — صافي الوقت: {_fmt_minutes(total_total)} — الخصم التقديري: {_fmt_money(total_ded)} — الأعلى تأثيرًا: {worst_txt} — ملاحظة: الرسوم في تبويب الأكثر تأثيرًا أصبحت مفصولة إلى 3 مؤشرات مستقلة: غياب قابل للخصم / تأخير / انصراف مبكر.")

        branch_map = {}
        for r in rows:
            b = r['branch'] or '(بدون فرع)'
            x = branch_map.setdefault(b, {'employees': 0, 'present': 0, 'absent': 0, 'paid': 0.0, 'charge': 0.0, 'late': 0, 'early': 0, 'ot': 0, 'net': 0, 'ded': 0.0})
            x['employees'] += 1; x['present'] += r['present']; x['absent'] += r['absent_days']; x['paid'] += r['paid_leave_used']; x['charge'] += r['chargeable_absence']; x['late'] += r['late']; x['early'] += r['early']; x['ot'] += r['overtime']; x['net'] += r['net_time']; x['ded'] += r['ded']
        branch_rows = [(b, d) for b, d in branch_map.items()]
        branch_rows.sort(key=lambda x: (-x[1]['ded'], -x[1]['charge'], -x[1]['net'], x[0]))
        self.tbl_branch.setRowCount(0)
        for b, d in branch_rows:
            rr = self.tbl_branch.rowCount(); self.tbl_branch.insertRow(rr)
            vals = [b, d['employees'], d['present'], d['absent'], f"{d['paid']:.2f}", f"{d['charge']:.2f}", d['late'], d['early'], _fmt_minutes(d['ot']), _fmt_minutes(d['net']), _fmt_money(d['ded'])]
            for c, val in enumerate(vals):
                self.tbl_branch.setItem(rr, c, QTableWidgetItem(str(val)))
        self.tbl_branch.resizeRowsToContents()
        chart_branch = [(b, d['net']) for b, d in branch_rows]
        chart_w = max(980, 240 * max(1, len(chart_branch)))
        self._set_safe_chart(self.lbl_branch_chart, self._draw_bar_chart('صافي الوقت حسب الفرع (بالساعات)', chart_branch, w=chart_w, h=340, value_formatter=self._fmt_chart_hours, label_max_chars=18), max_width=1600)

        top3 = rows[:3]
        self.tbl_top.setRowCount(0)
        for idx, r in enumerate(top3, start=1):
            vals = [idx, r['name'], r['branch'], r['present'], r['absent_days'], f"{r['absence_units']:.2f}", f"{r['paid_leave_used']:.2f}", f"{r['chargeable_absence']:.2f}", r['late'], r['early'], _fmt_minutes(r['overtime']), _fmt_minutes(r['net_time']), _fmt_money(r['ded'])]
            rr = self.tbl_top.rowCount(); self.tbl_top.insertRow(rr)
            for c, val in enumerate(vals):
                self.tbl_top.setItem(rr, c, QTableWidgetItem(str(val)))
        self.tbl_top.resizeRowsToContents()
        chart_top_abs = [(r['name'], r['chargeable_absence'] * 480.0) for r in top3]
        chart_top_late = [(r['name'], r['late']) for r in top3]
        chart_top_early = [(r['name'], r['early']) for r in top3]
        self._set_safe_chart(self.lbl_top_abs_chart, self._draw_bar_chart('أعلى 3 في الغياب القابل للخصم', chart_top_abs, w=560, h=320, value_formatter=self._fmt_chart_days, label_max_chars=18), max_width=760)
        self._set_safe_chart(self.lbl_top_late_chart, self._draw_bar_chart('أعلى 3 في التأخير', chart_top_late, w=560, h=320, value_formatter=self._fmt_chart_hours, label_max_chars=18), max_width=760)
        self._set_safe_chart(self.lbl_top_early_chart, self._draw_bar_chart('أعلى 3 في الانصراف المبكر', chart_top_early, w=560, h=320, value_formatter=self._fmt_chart_hours, label_max_chars=18), max_width=760)

        self.tbl_all.setRowCount(0)
        for idx, r in enumerate(rows, start=1):
            vals = [idx, r['name'], r['branch'], r['present'], r['absent_days'], f"{r['absence_units']:.2f}", f"{r['paid_leave_used']:.2f}", f"{r['chargeable_absence']:.2f}", r['late'], r['early'], _fmt_minutes(r['overtime']), _fmt_minutes(r['net_time']), f"{r['hours']:.2f}", _fmt_money(r['ded'])]
            rr = self.tbl_all.rowCount(); self.tbl_all.insertRow(rr)
            for c, val in enumerate(vals):
                self.tbl_all.setItem(rr, c, QTableWidgetItem(str(val)))
        self.tbl_all.resizeRowsToContents()
        chart_all = [(r['name'], r['impact_minutes']) for r in rows[:15]]
        chart_all_w = max(1100, 96 * max(6, len(chart_all)))
        self._set_safe_chart(self.lbl_all_chart, self._draw_bar_chart('كل الموظفين — أعلى 15 حسب التأثير الكلي (المعروض = أيام/ساعات)', chart_all, w=chart_all_w, h=400, value_formatter=self._fmt_chart_days, label_max_chars=20), max_width=1800)
        self.refresh_compare()

    def refresh_compare(self):
        m1 = self.cmb_m1.currentText().strip() or self.month
        m2 = self.cmb_m2.currentText().strip() or self.month
        br = self.cmb_branch.currentText().strip() or 'الكل'
        r1 = self._load_month_employee_rows(m1, br)
        r2 = self._load_month_employee_rows(m2, br)
        b1 = {}; b2 = {}
        for r in r1:
            d = b1.setdefault(r['branch'], {'charge': 0.0, 'net': 0, 'ded': 0.0})
            d['charge'] += r['chargeable_absence']; d['net'] += r['net_time']; d['ded'] += r['ded']
        for r in r2:
            d = b2.setdefault(r['branch'], {'charge': 0.0, 'net': 0, 'ded': 0.0})
            d['charge'] += r['chargeable_absence']; d['net'] += r['net_time']; d['ded'] += r['ded']
        branches = sorted(set(b1) | set(b2))
        total1 = sum(r['net_time'] for r in r1); total2 = sum(r['net_time'] for r in r2)
        charge1 = sum(r['chargeable_absence'] for r in r1); charge2 = sum(r['chargeable_absence'] for r in r2)
        diff_total = total1 - total2; rate = _pct(diff_total, total2) if total2 else (100.0 if total1 else 0.0)
        ded1 = round(sum(r['ded'] for r in r1), 2); ded2 = round(sum(r['ded'] for r in r2), 2)
        self.cmp_kpi.setText(f"مقارنة بين {m1} و {m2} — الفرع: {br} — صافي الوقت الأساسي: {_fmt_minutes(total1)} — صافي الوقت المقارنة: {_fmt_minutes(total2)} — غياب قابل للخصم: {charge1:.2f} / {charge2:.2f} يوم — الفرق: {_fmt_minutes(abs(diff_total))} — معدل التغير: {rate:.2f}% — خصم أساسي: {_fmt_money(ded1)} — خصم مقارنة: {_fmt_money(ded2)}")
        self.tbl_cmp_branch.setRowCount(0)
        branch_chart_data = []
        for b in branches:
            x1 = b1.get(b, {'charge': 0.0, 'net': 0, 'ded': 0.0}); x2 = b2.get(b, {'charge': 0.0, 'net': 0, 'ded': 0.0})
            diff = x1['net'] - x2['net']; pr = _pct(diff, x2['net']) if x2['net'] else (100.0 if x1['net'] else 0.0)
            rr = self.tbl_cmp_branch.rowCount(); self.tbl_cmp_branch.insertRow(rr)
            vals = [b, f"{x1['charge']:.2f}", f"{x2['charge']:.2f}", _fmt_minutes(x1['net']), _fmt_minutes(x2['net']), _fmt_minutes(abs(diff)), f"{pr:.2f}%", _fmt_money(x1['ded']), _fmt_money(x2['ded'])]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                if c == 6:
                    item.setBackground(QColor('#DCFCE7') if pr >= 0 else QColor('#FEE2E2'))
                self.tbl_cmp_branch.setItem(rr, c, item)
            branch_chart_data.append((b, abs(diff)))
        self.tbl_cmp_branch.resizeRowsToContents()
        self._set_safe_chart(self.lbl_cmp_branch_chart, self._draw_bar_chart('فرق صافي الوقت بين الشهرين حسب الفرع', branch_chart_data, w=max(980, 220 * max(1, len(branch_chart_data))), h=320), max_width=1700)

        map1 = {r['employee_id']: r for r in r1}; map2 = {r['employee_id']: r for r in r2}
        all_emp_ids = sorted(set(map1) | set(map2))
        cmp_rows = []
        for eid in all_emp_ids:
            a = map1.get(eid); b = map2.get(eid); base = a or b
            net_a = a['net_time'] if a else 0; net_b = b['net_time'] if b else 0
            ch_a = a['chargeable_absence'] if a else 0; ch_b = b['chargeable_absence'] if b else 0
            diff = net_a - net_b; pr = _pct(diff, net_b) if net_b else (100.0 if net_a else 0.0)
            cmp_rows.append({'name': base['name'], 'branch': base['branch'], 'ca': ch_a, 'cb': ch_b, 'na': net_a, 'nb': net_b, 'diff': diff, 'rate': pr, 'ded': a['ded'] if a else 0})
        cmp_rows.sort(key=lambda x: (-abs(x['diff']), -x['ca'], x['name']))
        self.tbl_cmp_emp.setRowCount(0)
        for idx, r in enumerate(cmp_rows[:20], start=1):
            vals = [idx, r['name'], r['branch'], f"{r['ca']:.2f}", f"{r['cb']:.2f}", _fmt_minutes(r['na']), _fmt_minutes(r['nb']), _fmt_minutes(abs(r['diff'])), f"{r['rate']:.2f}%", _fmt_money(r['ded'])]
            rr = self.tbl_cmp_emp.rowCount(); self.tbl_cmp_emp.insertRow(rr)
            for c, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                if c == 8:
                    item.setBackground(QColor('#DCFCE7') if r['rate'] >= 0 else QColor('#FEE2E2'))
                self.tbl_cmp_emp.setItem(rr, c, item)
        self.tbl_cmp_emp.resizeRowsToContents()
        emp_chart_data = [(r['name'], abs(r['diff'])) for r in cmp_rows[:12]]
        self._set_safe_chart(self.lbl_cmp_emp_chart, self._draw_bar_chart('فرق صافي الوقت بين الشهرين حسب الموظف', emp_chart_data, w=max(980, 110 * max(6, len(emp_chart_data))), h=320), max_width=1700)

    def export_excel(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            path, _ = QFileDialog.getSaveFileName(self, 'تصدير Excel', f'attendance_analytics_{self.month}.xlsx', 'Excel Files (*.xlsx)')
            if not path:
                return
            wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'الملخص'
            header_fill = PatternFill('solid', fgColor='2F5DA8'); white_font = Font(color='FFFFFF', bold=True); thin = Side(style='thin', color='D9E2EC')
            def dump_table(sheet, title, table):
                sheet.append([title]); sheet.append([])
                headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
                sheet.append(headers)
                for cell in sheet[sheet.max_row]:
                    cell.fill = header_fill; cell.font = white_font; cell.alignment = Alignment(horizontal='center'); cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
                for r in range(table.rowCount()):
                    vals = []
                    for c in range(table.columnCount()):
                        item = table.item(r, c); vals.append(item.text() if item else '')
                    sheet.append(vals)
                sheet.append([])
            ws.append(['تحليل الحضور والانصراف', self.month, self.branch]); ws.append([])
            dump_table(ws, 'ملخص الفروع', self.tbl_branch)
            ws2 = wb.create_sheet('الأكثر تأخيرًا'); dump_table(ws2, 'الأكثر تأخيرًا', self.tbl_top)
            ws3 = wb.create_sheet('كل الموظفين'); dump_table(ws3, 'كل الموظفين', self.tbl_all)
            ws4 = wb.create_sheet('مقارنة الفروع'); dump_table(ws4, 'مقارنة الفروع', self.tbl_cmp_branch); dump_table(ws4, 'مقارنة الموظفين', self.tbl_cmp_emp)
            for sh in wb.worksheets:
                for col in sh.columns:
                    max_len = 0
                    col_letter = col[0].column_letter
                    for cell in col:
                        try: max_len = max(max_len, len(str(cell.value or '')))
                        except Exception: pass
                    sh.column_dimensions[col_letter].width = min(28, max(12, max_len + 2))
            wb.save(path)
            _msg(self, 'تم', 'تم تصدير Excel بنجاح.')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير Excel: {e}', QMessageBox.Warning)

    def export_pdf(self):
        try:
            path, _ = QFileDialog.getSaveFileName(self, 'تصدير PDF', f'attendance_analytics_{self.month}.pdf', 'PDF Files (*.pdf)')
            if not path:
                return
            if not path.lower().endswith('.pdf'):
                path += '.pdf'
            writer = QPdfWriter(path)
            writer.setPageSize(QPageSize(QPageSize.A4))
            writer.setPageOrientation(QPageLayout.Portrait)
            writer.setResolution(120)
            p = QPainter(writer)
            width = writer.width(); y = 60
            p.drawText(0, y, width, 30, Qt.AlignHCenter, 'تحليل الحضور والانصراف'); y += 40
            p.drawText(40, y, width - 80, 20, Qt.AlignRight, self.lbl_summary.text()); y += 34
            def draw_table(title, table):
                nonlocal y
                p.drawText(40, y, width - 80, 22, Qt.AlignRight, title); y += 26
                headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
                col_w = int((width - 80) / max(1, len(headers)))
                row_h = 22
                x0 = 40
                for i, h in enumerate(headers):
                    p.fillRect(x0 + i * col_w, y, col_w, row_h, QColor('#2F5DA8')); p.setPen(QColor('#FFFFFF')); p.drawRect(x0 + i * col_w, y, col_w, row_h); p.drawText(x0 + i * col_w + 2, y + 4, col_w - 4, row_h - 8, Qt.AlignCenter | Qt.TextWordWrap, h)
                y += row_h
                p.setPen(QColor('#111827'))
                limit = min(table.rowCount(), 20)
                for r in range(limit):
                    if y > writer.height() - 120:
                        writer.newPage(); y = 60
                    for c in range(table.columnCount()):
                        txt = table.item(r, c).text() if table.item(r, c) else ''
                        p.drawRect(x0 + c * col_w, y, col_w, row_h)
                        p.drawText(x0 + c * col_w + 2, y + 4, col_w - 4, row_h - 8, Qt.AlignCenter | Qt.TextWordWrap, txt)
                    y += row_h
                y += 20
            draw_table('ملخص الفروع', self.tbl_branch)
            draw_table('الأكثر تأخيرًا', self.tbl_top)
            draw_table('مقارنة الفروع', self.tbl_cmp_branch)
            p.end()
            _msg(self, 'تم', 'تم تصدير PDF بنجاح.')
        except Exception as e:
            _msg(self, 'خطأ', f'تعذر تصدير PDF: {e}', QMessageBox.Warning)



class AttendanceAuditLogWidget(QWidget):
    def __init__(self, session_factory, current_user: str | None = None):
        super().__init__()
        self.session_factory = session_factory
        self.current_user = current_user or 'system'
        self._rows = []
        _apply_light_theme(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(12,12,12,12); root.setSpacing(10)
        title = QLabel('سجل عمليات الحضور'); title.setAlignment(Qt.AlignCenter); title.setStyleSheet('font-size:16px;font-weight:800;')
        root.addWidget(title)
        kpis = QHBoxLayout()
        self.lbl_total = QLabel('إجمالي: 0'); self.lbl_daily = QLabel('اليومي: 0'); self.lbl_month = QLabel('الشهري: 0'); self.lbl_fix = QLabel('التصحيح: 0'); self.lbl_delete = QLabel('الحذف: 0')
        for w in (self.lbl_total, self.lbl_daily, self.lbl_month, self.lbl_fix, self.lbl_delete):
            w.setStyleSheet('background:#F8FAFC;border:1px solid #D9E2EC;border-radius:10px;padding:8px 12px;font-weight:700;')
            kpis.addWidget(w)
        kpis.addStretch(1)
        root.addLayout(kpis)
        f1 = QHBoxLayout()
        self.cmb_action = QComboBox(); self.cmb_action.addItems(['الكل','ATTENDANCE_DAILY_SAVE','ATTENDANCE_MONTH_SAVE','ATTENDANCE_DATE_FIX','ATTENDANCE_DELETE'])
        self.cmb_month = QComboBox(); self.cmb_month.addItem('الكل')
        self.cmb_branch = QComboBox(); self.cmb_branch.addItem('الكل')
        self.txt_user = QLineEdit(); self.txt_user.setPlaceholderText('المستخدم')
        self.txt_search = QLineEdit(); self.txt_search.setPlaceholderText('بحث في التفاصيل')
        f1.addWidget(QLabel('العملية:')); f1.addWidget(self.cmb_action)
        f1.addWidget(QLabel('الشهر:')); f1.addWidget(self.cmb_month)
        f1.addWidget(QLabel('الفرع:')); f1.addWidget(self.cmb_branch)
        f1.addWidget(QLabel('المستخدم:')); f1.addWidget(self.txt_user)
        f1.addWidget(self.txt_search)
        root.addLayout(f1)
        f2 = QHBoxLayout()
        self.dt_from = QDateEdit(); self.dt_from.setCalendarPopup(True); self.dt_from.setDate(QDate.currentDate().addMonths(-1))
        self.dt_to = QDateEdit(); self.dt_to.setCalendarPopup(True); self.dt_to.setDate(QDate.currentDate())
        self.btn_refresh = QPushButton('تحديث')
        self.btn_xlsx = QPushButton('تصدير Excel')
        self.btn_pdf = QPushButton('تصدير PDF')
        f2.addWidget(QLabel('من:')); f2.addWidget(self.dt_from)
        f2.addWidget(QLabel('إلى:')); f2.addWidget(self.dt_to)
        f2.addStretch(1); f2.addWidget(self.btn_refresh); f2.addWidget(self.btn_xlsx); f2.addWidget(self.btn_pdf)
        root.addLayout(f2)
        self.table = QTableWidget(0,8)
        self.table.setHorizontalHeaderLabels(['الوقت','المستخدم','العملية','الشهر','الفرع','عدد المتأثرين','ملخص','التفاصيل'])
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        root.addWidget(self.table,1)
        self.details = QTextEdit(); self.details.setReadOnly(True); self.details.setPlaceholderText('تفاصيل السجل المحدد')
        root.addWidget(self.details)
        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_xlsx.clicked.connect(lambda: _export_table_to_excel(self, self.table, 'attendance_audit.xlsx'))
        self.btn_pdf.clicked.connect(lambda: _export_table_to_pdf(self, self.table, 'سجل عمليات الحضور', 'attendance_audit.pdf'))
        self.table.itemSelectionChanged.connect(self.show_details)
        for w in (self.cmb_action, self.cmb_month, self.cmb_branch):
            w.currentIndexChanged.connect(self.apply_filters)
        self.txt_user.textChanged.connect(self.apply_filters)
        self.txt_search.textChanged.connect(self.apply_filters)
        self.refresh()

    def refresh(self):
        con = sqlite3.connect(_db_path())
        cur = con.cursor()
        cur.execute("SELECT created_at, username, action, month, branch, details FROM audit_log WHERE action LIKE 'ATTENDANCE_%' ORDER BY COALESCE(created_at,'') DESC, id DESC LIMIT 3000")
        rows = cur.fetchall(); con.close()
        self._rows = []
        months = {'الكل'}; branches = {'الكل'}
        for created_at, username, action, month, branch, details in rows:
            info = _parse_audit_details(details)
            count = info.get('count') or info.get('total_affected') or info.get('affected_cells') or info.get('deleted_count') or 0
            summary = info.get('summary') or info.get('date') or info.get('month') or ''
            rec = {
                'created_at': created_at or '', 'username': username or '', 'action': action or '', 'month': month or '', 'branch': branch or '',
                'count': str(count), 'summary': str(summary), 'details': json.dumps(info, ensure_ascii=False, indent=2)
            }
            self._rows.append(rec)
            if rec['month']: months.add(rec['month'])
            if rec['branch']: branches.add(rec['branch'])
        self.cmb_month.blockSignals(True); self.cmb_month.clear(); self.cmb_month.addItems(sorted(months, reverse=True)); self.cmb_month.blockSignals(False)
        self.cmb_branch.blockSignals(True); self.cmb_branch.clear(); self.cmb_branch.addItems(sorted(branches)); self.cmb_branch.blockSignals(False)
        self.apply_filters()

    def apply_filters(self):
        from_dt = self.dt_from.date().toPython(); to_dt = self.dt_to.date().toPython()
        action = self.cmb_action.currentText(); month = self.cmb_month.currentText(); branch = self.cmb_branch.currentText(); username = self.txt_user.text().strip().lower(); search = self.txt_search.text().strip().lower()
        rows = []
        for rec in self._rows:
            try:
                rec_dt = datetime.strptime((rec['created_at'] or '')[:19], '%Y-%m-%d %H:%M:%S').date()
            except Exception:
                rec_dt = date.today()
            if rec_dt < from_dt or rec_dt > to_dt:
                continue
            if action != 'الكل' and rec['action'] != action:
                continue
            if month != 'الكل' and rec['month'] != month:
                continue
            if branch != 'الكل' and rec['branch'] != branch:
                continue
            if username and username not in rec['username'].lower():
                continue
            if search and search not in (rec['summary'] + ' ' + rec['details']).lower():
                continue
            rows.append(rec)
        self.table.setRowCount(0)
        counts = {'daily':0,'month':0,'fix':0,'delete':0}
        for rec in rows:
            r = self.table.rowCount(); self.table.insertRow(r)
            vals = [rec['created_at'], rec['username'], rec['action'], rec['month'], rec['branch'], rec['count'], rec['summary'], rec['details']]
            for c,val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                if rec['action'] == 'ATTENDANCE_DATE_FIX':
                    item.setBackground(QColor('#FFF3CD'))
                elif rec['action'] == 'ATTENDANCE_MONTH_SAVE':
                    item.setBackground(QColor('#E8F0FE'))
                elif rec['action'] == 'ATTENDANCE_DAILY_SAVE':
                    item.setBackground(QColor('#E8F5E9'))
                elif rec['action'] == 'ATTENDANCE_DELETE':
                    item.setBackground(QColor('#FDECEA'))
                self.table.setItem(r,c,item)
            if rec['action'] == 'ATTENDANCE_DAILY_SAVE': counts['daily'] += 1
            elif rec['action'] == 'ATTENDANCE_MONTH_SAVE': counts['month'] += 1
            elif rec['action'] == 'ATTENDANCE_DATE_FIX': counts['fix'] += 1
            elif rec['action'] == 'ATTENDANCE_DELETE': counts['delete'] += 1
        self.lbl_total.setText(f'إجمالي: {len(rows)}')
        self.lbl_daily.setText(f'اليومي: {counts["daily"]}')
        self.lbl_month.setText(f'الشهري: {counts["month"]}')
        self.lbl_fix.setText(f'التصحيح: {counts["fix"]}')
        self.lbl_delete.setText(f'الحذف: {counts["delete"]}')
        self.table.resizeRowsToContents()
        self.show_details()

    def show_details(self):
        row = self.table.currentRow()
        if row < 0:
            self.details.clear(); return
        item = self.table.item(row, 7)
        self.details.setPlainText(item.text() if item else '')
