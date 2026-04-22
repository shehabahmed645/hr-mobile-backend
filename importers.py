
from __future__ import annotations
from datetime import datetime, date
from typing import Optional
import openpyxl
from sqlalchemy.orm import Session
from sqlalchemy import select

from models import Employee, Attendance

def _to_date(x) -> Optional[date]:
    if x is None:
        return None
    if isinstance(x, date) and not isinstance(x, datetime):
        return x
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, str):
        try:
            return datetime.strptime(x.strip(), "%Y-%m-%d").date()
        except Exception:
            return None
    return None

def import_attendance_from_excel(session: Session, path: str, sheet_name: str = "Attendance") -> dict:
    """
    Import attendance rows.
    Columns supported:
      - EmployeeCode or NationalId
      - Date (YYYY-MM-DD)
      - CheckIn, CheckOut (HH:MM)
      - LateMinutes (int)
      - Absent (0/1)
    """
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.active

    # header map
    headers = {}
    for col in range(1, ws.max_column + 1):
        v = ws.cell(row=1, column=col).value
        if v:
            headers[str(v).strip().lower()] = col

    def col(*names):
        for n in names:
            if n.lower() in headers:
                return headers[n.lower()]
        return None

    c_empcode = col("employeecode", "employee_code", "code")
    c_nid = col("nationalid", "national_id", "nid")
    c_date = col("date", "day")
    c_in = col("checkin", "check_in", "in")
    c_out = col("checkout", "check_out", "out")
    c_late = col("lateminutes", "late_minutes", "late")
    c_abs = col("absent", "absence")

    inserted = 0
    updated = 0
    skipped = 0

    for r in range(2, ws.max_row + 1):
        emp_code = ws.cell(row=r, column=c_empcode).value if c_empcode else None
        nid = ws.cell(row=r, column=c_nid).value if c_nid else None
        day_val = ws.cell(row=r, column=c_date).value if c_date else None
        day = _to_date(day_val)
        if not day:
            skipped += 1
            continue

        employee = None
        if emp_code:
            employee = session.execute(select(Employee).where(Employee.code == str(emp_code).strip())).scalar_one_or_none()
        if not employee and nid:
            employee = session.execute(select(Employee).where(Employee.national_id == str(nid).strip())).scalar_one_or_none()

        if not employee:
            skipped += 1
            continue

        check_in = str(ws.cell(row=r, column=c_in).value).strip() if c_in and ws.cell(row=r, column=c_in).value else None
        check_out = str(ws.cell(row=r, column=c_out).value).strip() if c_out and ws.cell(row=r, column=c_out).value else None
        late = int(ws.cell(row=r, column=c_late).value or 0) if c_late else 0
        absent = bool(int(ws.cell(row=r, column=c_abs).value or 0)) if c_abs else False

        existing = session.execute(
            select(Attendance).where(Attendance.employee_id == employee.id, Attendance.day == day)
        ).scalar_one_or_none()

        if existing:
            existing.check_in = check_in
            existing.check_out = check_out
            existing.late_minutes = late
            existing.absent = absent
            # keep category stable; if missing set it
            if not getattr(existing,'category',None):
                try:
                    existing.category = category
                except Exception:
                    pass
            updated += 1
        else:
            session.add(Attendance(
                employee_id=employee.id,
                category=category,
                day=day,
                check_in=check_in,
                check_out=check_out,
                late_minutes=late,
                absent=absent,
            ))
            inserted += 1

    session.commit()
    return {"inserted": inserted, "updated": updated, "skipped": skipped}
