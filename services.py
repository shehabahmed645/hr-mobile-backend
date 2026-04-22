
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime
import math
from sqlalchemy import select, func, case, or_
from sqlalchemy.orm import Session

from models import Employee, Sequence, Attendance, Advance, CarriedLoan, CarriedLoanInstallment, Branch, PayrollLine, PayrollRun

DEFAULT_BRANCHES = [
    "الإدارة",
    "افندينا المسلة",
    "افندينا البحر",
    "افندينا وسط البلد",
    "ريزو",
    "مركز التجهيز",
    "فندق الهني داي",
    "مطعم قارون",
    "فندق قارون",
]

BRANCHES = list(DEFAULT_BRANCHES)

FAWRY_5_BRANCHES = {"ريزو", "مركز التجهيز", "فندق الهني داي", "مطعم قارون", "فندق قارون"}

SALARY_TYPES = ["فيزا", "مانوال", "فوري"]


def normalize_branch_name(name: str | None) -> str:
    raw = str(name or "")
    raw = raw.replace("‏", "").replace("‎", "").replace("﻿", "")
    raw = " ".join(raw.strip().split())
    if not raw:
        return ""

    alias_map = {
        "الادارة": "الإدارة",
        "ادارة": "الإدارة",
        "الإدارة": "الإدارة",
        "الإداره": "الإدارة",
        "قارون": "مطعم قارون",
        "مركز تجهيز": "مركز التجهيز",
        "مركزالتجهيز": "مركز التجهيز",
        "فندق هني داي": "فندق الهني داي",
        "هني داي": "فندق الهني داي",
        "هوليدي": "فندق الهني داي",
    }
    return alias_map.get(raw, raw)


def branch_matches(left: str | None, right: str | None) -> bool:
    """Loose branch comparison for legacy data without rewriting stored values."""
    return normalize_branch_name(left) == normalize_branch_name(right)


def _is_invalid_branch_value(value) -> bool:
    raw = str(value or '').strip()
    return raw in {'', '0', '0.0', 'None', 'none', 'NULL', 'null', 'غير محدد'}


def pick_effective_branch_name(*values) -> str:
    """Pick the first usable branch name from multiple legacy sources.

    Priority matters because some historical payroll rows contain placeholder branch
    values such as 0/None while employee.branch is still correct.
    """
    for value in values:
        if _is_invalid_branch_value(value):
            continue
        norm = normalize_branch_name(str(value).strip())
        if norm and not _is_invalid_branch_value(norm):
            return norm
    return ''


def get_master_branches(session_factory) -> list[str]:
    """Return the single authoritative branch list from the branches master table.

    This is the only source that should drive branch filters and branch-based UI.
    Legacy transaction tables are intentionally excluded so placeholder values such
    as 0/None never appear as pseudo-branches in the application.
    """
    names: list[str] = []
    seen: set[str] = set()

    def _add(v):
        if _is_invalid_branch_value(v):
            return
        n = normalize_branch_name(str(v).strip())
        if n and not _is_invalid_branch_value(n) and n not in seen:
            seen.add(n)
            names.append(n)

    try:
        with session_factory() as s:
            for (name,) in s.execute(
                select(Branch.name)
                .where(or_(Branch.is_active == True, Branch.is_active.is_(None)))
                .order_by(Branch.id)
            ).all():
                _add(name)
    except Exception:
        pass

    # Safe fallback only when master data is temporarily empty/unavailable.
    if not names:
        for n in DEFAULT_BRANCHES:
            _add(n)

    return names


def refresh_runtime_branches(session_factory) -> list[str]:
    """Refresh the shared in-memory branch cache from the master branch source only."""
    BRANCHES[:] = get_master_branches(session_factory)
    return list(BRANCHES)


def peek_next_employee_code(session: Session) -> str:
    """Return the next employee code WITHOUT incrementing the sequence."""
    seq = session.get(Sequence, "employee_code")
    current = seq.value if seq else 0
    return f"EMP{(current + 1):04d}"


def next_employee_code(session: Session) -> str:
    seq = session.get(Sequence, "employee_code")
    if not seq:
        seq = Sequence(name="employee_code", value=0)
        session.add(seq)
        session.flush()
    seq.value += 1
    session.flush()
    return f"EMP{seq.value:04d}"

def fellowship_amount(salary: float) -> float:
    return 50.0 if salary >= 5000 else 35.0

def fawry_commission(branch: str, amount_base: float) -> float:
    """Commission for فوري.

    القاعدة المطلوبة (مثل Excel):
    - فروع محددة: 5 جنيه على كل 1000 (0.5%)
    - باقي الفروع: 3 جنيه على كل 1000 (0.3%)
    - أقل عمولة = 5 أو 3 حتى لو المبلغ أقل من 1000
    - تُحسب على كامل المبلغ (ليست شرائح للألف)
    - تُعرض برقمين عشريين
    """
    amount_base = float(amount_base or 0.0)
    if amount_base <= 0:
        return 0.0

    # rate_per_thousand is a fixed amount per 1000
    rate_per_thousand = 5.0 if branch in FAWRY_5_BRANCHES else 3.0
    rate = rate_per_thousand / 1000.0  # 0.005 or 0.003

    commission = max(amount_base * rate, rate_per_thousand)
    # keep 2 decimals (like Excel display)
    return float(round(commission + 1e-9, 2))

def month_range(month: str | date | datetime) -> tuple[date, date]:
    """Return (start, end) range for a given month.

    Accepts:
      - str in format 'YYYY-MM'
      - datetime.date / datetime.datetime
    """
    if isinstance(month, datetime):
        y, m = month.year, month.month
    elif isinstance(month, date):
        y, m = month.year, month.month
    else:
        # month: YYYY-MM
        y, m = map(int, str(month).split("-"))
    start = date(y, m, 1)
    if m == 12:
        end = date(y + 1, 1, 1)
    else:
        end = date(y, m + 1, 1)
    return start, end

def sum_advances_for_employee(session: Session, employee_id: int, month: str, category: str = 'normal') -> float:
    """Sum advances *amounts* for the given month.

    ملاحظة مهمة (حسب ملاحظات الاختبار):
    - إجمالي السلف = السلف اليومية + سلف يوم 20 (المبالغ المصروفة).
    - حقل installment_deduction يُستخدم لعرض/تسجيل "قسط" (معلومة) ولا يُضاف على إجمالي السلف
      حتى لا يحدث تضاعف في الإجمالي داخل شاشة المرتبات/كشف الحساب.
    """
    start, end = month_range(month)
    q = select(func.coalesce(func.sum(Advance.amount), 0.0)).where(
        Advance.employee_id == employee_id,
        Advance.day >= start,
        Advance.day < end,
        (Advance.category == category) if category=='pilot' else or_(Advance.category=='normal', Advance.category.is_(None), Advance.category=='')
    )
    return float(session.execute(q).scalar_one() or 0.0)


def sum_advance_installments_for_employee(session: Session, employee_id: int, month: str, category: str = 'normal') -> float:
    """Sum 'installment_deduction' values for advances within the month.

    يُستخدم في كشف الحساب كتفاصيل/قسط (ولا يدخل ضمن إجمالي السلف المصروفة).
    """
    start, end = month_range(month)
    q = select(func.coalesce(func.sum(Advance.installment_deduction), 0.0)).where(
        Advance.employee_id == employee_id,
        Advance.day >= start,
        Advance.day < end,
        (Advance.category == category) if category=='pilot' else or_(Advance.category=='normal', Advance.category.is_(None), Advance.category=='')
    )
    return float(session.execute(q).scalar_one() or 0.0)


def sum_commission_for_employee(session: Session, employee_id: int, month: str, category: str = 'normal') -> float:
    start, end = month_range(month)
    q = select(func.coalesce(func.sum(Advance.commission), 0.0)).where(
        Advance.employee_id == employee_id,
        Advance.day >= start,
        Advance.day < end,
        (Advance.category == category) if category=='pilot' else or_(Advance.category=='normal', Advance.category.is_(None), Advance.category=='')
    )
    return float(session.execute(q).scalar_one())


def sum_carried_installments_for_employee(session: Session, employee_id: int, month: str, branch: str | None = None, category: str = 'normal') -> float:
    """Sum scheduled installments for carried loans for the given month.
    These are extra deductions that should be subtracted from payroll in the selected month.
    """
    q = (
        select(func.coalesce(func.sum(CarriedLoanInstallment.amount), 0.0))
        .select_from(CarriedLoanInstallment)
        .join(CarriedLoan, CarriedLoan.id == CarriedLoanInstallment.loan_id)
        .where(
            CarriedLoan.employee_id == employee_id,
            (CarriedLoan.category == category) if category=='pilot' else or_(CarriedLoan.category=='normal', CarriedLoan.category.is_(None), CarriedLoan.category==''),
            (CarriedLoan.category == category) if category=='pilot' else or_(CarriedLoan.category=='normal', CarriedLoan.category.is_(None), CarriedLoan.category==''),
            CarriedLoan.active == True,
            CarriedLoanInstallment.month == str(month),
        )
    )
    if branch:
        q = q.where(CarriedLoan.branch == branch)
    return float(session.execute(q).scalar_one() or 0.0)


def sum_carried_out_amount_for_employee(session: Session, employee_id: int, month: str, branch: str | None = None, category: str = 'normal') -> float:
    """Sum carried-out amounts created in the given month.

    Meaning: an amount that should be *removed* from this month's payroll "السلف" because it was
    deferred (مرحّل) to be collected as installments starting from next months.

    We use CarriedLoan.original_amount as the carried-out amount.
    """
    q = (
        select(func.coalesce(func.sum(CarriedLoan.original_amount), 0.0))
        .where(
            CarriedLoan.employee_id == employee_id,
            (CarriedLoan.category == category) if category=='pilot' else or_(CarriedLoan.category=='normal', CarriedLoan.category.is_(None), CarriedLoan.category==''),
            (CarriedLoan.category == category) if category=='pilot' else or_(CarriedLoan.category=='normal', CarriedLoan.category.is_(None), CarriedLoan.category==''),
            CarriedLoan.created_month == str(month),
        )
    )
    if branch:
        q = q.where(CarriedLoan.branch == branch)
    return float(session.execute(q).scalar_one() or 0.0)

def apply_carried_installments_for_month(session: Session, month: str, branch: str, category: str = 'normal'):
    """Apply (mark applied) carried-loan installments for the month and reduce remaining balances.
    Idempotent: installments are applied only once per loan+month (using applied flag).
    """
    rows = session.execute(
        select(CarriedLoanInstallment, CarriedLoan)
        .join(CarriedLoan, CarriedLoan.id == CarriedLoanInstallment.loan_id)
        .where(
            CarriedLoan.branch == branch,
            CarriedLoan.active == True,
            CarriedLoanInstallment.month == str(month),
            CarriedLoanInstallment.applied == False,
            (CarriedLoan.category == category) if category=='pilot' else or_(CarriedLoan.category=='normal', CarriedLoan.category.is_(None), CarriedLoan.category==''),
        )
    ).all()

    now = datetime.utcnow()
    for inst, loan in rows:
        amt = float(inst.amount or 0.0)
        if amt <= 0:
            inst.applied = True
            inst.applied_at = now
            continue

        remaining = float(loan.remaining_balance or 0.0)
        applied_amt = min(amt, remaining) if remaining > 0 else 0.0

        loan.remaining_balance = round(max(0.0, remaining - applied_amt), 2)
        inst.applied = True
        inst.applied_at = now

        if loan.remaining_balance <= 0.0001:
            loan.remaining_balance = 0.0
            loan.active = False


def days_worked_for_employee(session: Session, employee_id: int, month: str, category: str = 'normal') -> float:
    start, end = month_range(month)
    q = select(func.count(Attendance.id)).where(
        Attendance.employee_id == employee_id,
        Attendance.day >= start,
        Attendance.day < end,
        Attendance.absent == False,
        (Attendance.category == category) if category=='pilot' else or_(Attendance.category=='normal', Attendance.category.is_(None), Attendance.category=='')
    )
    return float(session.execute(q).scalar_one() or 0.0)

@dataclass
class PayrollResult:
    net_salary: float
    total_due: float
    total_due_with_commission: float
    advances_total: float
    commission: float
    fellowship: float
    app_amount: float
    insurance_amount: float
    deduction_amount: float


def compute_payroll(
    *,
    base_salary: float,
    days_worked: float,
    advances_total: float,
    app_days: float,
    insurance_percent: float = 0.0,
    deduction_days: float = 0.0,
    commission: float = 0.0,
    fellowship_override: float | None = None,
) -> PayrollResult:
    """Compute payroll amounts.

    Rules:
      - Day value = salary / 30
      - Gross work = day_value * days_worked
      - Deductions are entered as days (deduction_days) and subtracted from gross work.
      - Applications are entered as days (app_days) and added as day_value * app_days.
      - Insurance input: treated as a fixed amount (خصم تأمين يدوي) entered in the payroll screen.
      - Fellowship (صندوق الزمالة) follows the existing rule.
      - Total due = net_salary + app_amount - fellowship - insurance_amount
      - Total due with commission adds fawry commission.
    """
    base_salary = float(base_salary or 0.0)
    day_value = base_salary / 30.0 if base_salary else 0.0

    days_worked = max(0.0, float(days_worked or 0.0))
    app_days = max(0.0, float(app_days or 0.0))
    deduction_days = max(0.0, float(deduction_days or 0.0))

    gross_work = day_value * float(days_worked)
    deduction_amount = day_value * float(deduction_days)

    # Net salary may become negative if advances/deductions exceed earned amount.
    # Business requirement: do not allow negative amounts to appear in payroll outputs.
    net_salary_raw = gross_work - deduction_amount - float(advances_total or 0.0)

    # Business requirement:
    # - Do not show negative amounts.
    # - "التطبيقات" (app_amount) should always be added to what the employee is entitled to.
    #   Deductions like fellowship/insurance should not reduce applications below zero when salary part is already zero.
    salary_after_adv = max(0.0, float(net_salary_raw))
    app_amount = day_value * float(app_days)

    fellowship = float(fellowship_override) if fellowship_override is not None else fellowship_amount(base_salary)

    insurance_amount = float(insurance_percent or 0.0)
    if insurance_amount < 0:
        insurance_amount = 0.0

    # Final due should apply fellowship/insurance to the whole entitlement
    # (salary after advances + applications), not only the salary portion.
    total_due_raw = float(salary_after_adv or 0.0) + float(app_amount or 0.0) - float(fellowship or 0.0) - float(insurance_amount or 0.0)
    total_due = max(0.0, float(total_due_raw))

    total_due_with_commission_raw = total_due_raw + float(commission or 0.0)
    total_due_with_commission = max(0.0, float(total_due_with_commission_raw))

    return PayrollResult(
        net_salary=round(float(salary_after_adv or 0.0), 2),
        total_due=round(total_due, 2),
        total_due_with_commission=round(total_due_with_commission, 2),
        advances_total=round(float(advances_total or 0.0), 2),
        commission=round(float(commission or 0.0), 2),
        fellowship=round(float(fellowship or 0.0), 2),
        app_amount=round(float(app_amount or 0.0), 2),
        insurance_amount=round(float(insurance_amount or 0.0), 2),
        deduction_amount=round(float(deduction_amount or 0.0), 2),
    )


def compute_effective_payroll_values(session: Session, line, run, emp) -> dict:
    """Return the effective payroll values used by UI/reports.

    Important stability rule:
    Reports must match the payroll screen after save, so this function reads the
    saved PayrollLine snapshot first, then applies explicit manual overrides only.
    It does *not* recompute from current employee/advance state.
    """
    branch = pick_effective_branch_name(
        getattr(emp, "branch", None),
        getattr(line, "employee_branch_snapshot", None),
        getattr(line, "branch_snapshot", None),
        getattr(run, "branch", None),
    ) or "غير محدد"
    category = (getattr(line, "category", None) or getattr(run, "category", None) or "normal").strip() or "normal"
    employee_id = int(getattr(emp, "id"))
    salary_type = (
        getattr(line, "payment_type_snapshot", None)
        or getattr(emp, "salary_type", "")
        or ""
    ).strip()

    fellowship = float(getattr(line, "fellowship", 0.0) or 0.0)
    try:
        if bool(int(getattr(line, "fellowship_manual_enabled", 0) or 0)):
            fellowship = float(getattr(line, "fellowship_manual", 0.0) or 0.0)
    except Exception:
        pass

    commission = float(getattr(line, "commission", 0.0) or 0.0)
    if getattr(line, "commission_manual", None) is not None:
        commission = float(getattr(line, "commission_manual", 0.0) or 0.0)

    net_salary = float(getattr(line, "net_salary", 0.0) or 0.0)
    insurance_amount = max(0.0, float(getattr(line, "insurance_percent", 0.0) or 0.0))
    total_due = float(getattr(line, "total_due", 0.0) or 0.0)
    total_due_with_commission = float(getattr(line, "total_due_with_commission", 0.0) or 0.0)

    # If manual values were edited but snapshot totals somehow were not refreshed,
    # rebuild only from the stored snapshot components to keep reports coherent.
    if abs((total_due_with_commission or 0.0) - ((total_due or 0.0) + (commission or 0.0))) > 0.01:
        total_due_with_commission = float(total_due or 0.0) + float(commission or 0.0)

    return {
        "branch": branch,
        "employee_id": employee_id,
        "salary_type": salary_type,
        "category": category,
        "net_salary": net_salary,
        "fellowship": fellowship,
        "insurance": insurance_amount,
        "commission": commission,
        "total_due": total_due,
        "total_due_with_commission": total_due_with_commission,
    }


def _employee_category_from_title(job_title: str | None) -> str:
    title = (job_title or "").strip()
    return "pilot" if title == "طيار" else "normal"


def iter_effective_payroll_rows(session: Session, month: str, category: str | None = None, selected_branches: set[str] | None = None, active_only: bool = True):
    """Unified payroll source of truth for reports.

    Final parity rule:
    - visible report rows must follow the same employee universe as the payroll UI
      (current employee branch + current category by job title)
    - money values come from the latest saved payroll run for that branch/category
    - stale payroll lines for employees moved to another branch/category are ignored
    """
    selected_norm = {normalize_branch_name(b) for b in (selected_branches or set()) if b}

    run_rows = session.execute(
        select(PayrollRun)
        .where(PayrollRun.month == month)
        .order_by(PayrollRun.id.desc())
    ).scalars().all()
    latest_run_by_key: dict[tuple[str, str], PayrollRun] = {}
    for run in run_rows:
        branch_key = normalize_branch_name(getattr(run, 'branch', None))
        if not branch_key:
            continue
        run_cat_raw = (getattr(run, 'category', None) or 'normal').strip() or 'normal'
        run_cat = 'pilot' if run_cat_raw == 'pilot' else 'normal'
        if category:
            if category == 'pilot' and run_cat != 'pilot':
                continue
            if category != 'pilot' and run_cat == 'pilot':
                continue
        if selected_norm and branch_key not in selected_norm:
            continue
        key = (branch_key, run_cat)
        if key not in latest_run_by_key:
            latest_run_by_key[key] = run

    line_rows = session.execute(
        select(PayrollLine)
        .join(PayrollRun, PayrollRun.id == PayrollLine.payroll_run_id)
        .where(PayrollRun.month == month)
        .order_by(PayrollLine.id.desc())
    ).scalars().all()
    line_by_run_emp: dict[tuple[int, int], PayrollLine] = {}
    for line in line_rows:
        rid = int(getattr(line, 'payroll_run_id', 0) or 0)
        eid = int(getattr(line, 'employee_id', 0) or 0)
        if rid and eid and (rid, eid) not in line_by_run_emp:
            line_by_run_emp[(rid, eid)] = line

    emp_q = select(Employee).order_by(Employee.code)
    if active_only:
        emp_q = emp_q.where(Employee.is_active == True)
    employees = session.execute(emp_q).scalars().all()

    out = []
    for emp in employees:
        branch_key = normalize_branch_name(getattr(emp, 'branch', None))
        if not branch_key:
            continue
        if selected_norm and branch_key not in selected_norm:
            continue
        emp_cat = _employee_category_from_title(getattr(emp, 'job_title', None))
        if category:
            if category == 'pilot' and emp_cat != 'pilot':
                continue
            if category != 'pilot' and emp_cat == 'pilot':
                continue
        run = latest_run_by_key.get((branch_key, emp_cat))
        line = line_by_run_emp.get((int(getattr(run, 'id', 0) or 0), int(getattr(emp, 'id', 0) or 0))) if run else None
        if line is None:
            eff = {
                'branch': branch_key,
                'employee_id': int(getattr(emp, 'id', 0) or 0),
                'salary_type': (getattr(emp, 'salary_type', '') or '').strip(),
                'category': emp_cat,
                'net_salary': 0.0,
                'fellowship': 0.0,
                'insurance': 0.0,
                'commission': 0.0,
                'total_due': 0.0,
                'total_due_with_commission': 0.0,
            }
            eff['source_run_id'] = int(getattr(run, 'id', 0) or 0) if run else 0
        else:
            eff = compute_effective_payroll_values(session, line, run, emp)
            eff['source_run_id'] = int(getattr(run, 'id', 0) or 0) if run else 0
        eff['employee_code'] = getattr(emp, 'code', '') or ''
        eff['employee_name'] = getattr(emp, 'name', '') or ''
        eff['job_title'] = getattr(emp, 'job_title', '') or ''
        out.append(eff)
    return out




def aggregate_monthly_payroll_report(session: Session, month: str, category: str | None = None, selected_branches: set[str] | None = None) -> list[dict]:
    """Return month-end/report-center rows using the exact payroll row source.

    Each output row represents one visible line in month-end/report-center: branch + category.
    We intentionally derive rows from effective payroll rows first, then attach advances for the
    same employee set and same category. This prevents phantom pilot rows or mixed-category totals.

    Safe unification rule:
    - filters and visible branch rows must come from the master branches table
    - numeric values still come from payroll/advance data only
    - missing branches are injected as zero rows instead of disappearing from the tables
    """

    def _empty_row(branch_name: str, cat_key: str) -> dict:
        return {
            "branch": branch_name,
            "category": cat_key,
            "emps": set(),
            "net": 0.0,
            "comm": 0.0,
            "fellow": 0.0,
            "ins": 0.0,
            "total_due": 0.0,
            "total_due_with_commission": 0.0,
            "adv_daily": 0.0,
            "adv_day20": 0.0,
            "visa": set(),
            "fawry": set(),
            "manual": set(),
        }

    def _session_master_branches() -> list[str]:
        names: list[str] = []
        seen: set[str] = set()
        try:
            rows = session.execute(
                select(Branch.name)
                .where(or_(Branch.is_active == True, Branch.is_active.is_(None)))
                .order_by(Branch.id)
            ).all()
        except Exception:
            rows = []
        for (name,) in rows:
            if _is_invalid_branch_value(name):
                continue
            norm = normalize_branch_name(name)
            if norm and not _is_invalid_branch_value(norm) and norm not in seen:
                seen.add(norm)
                names.append(norm)
        if not names:
            for name in DEFAULT_BRANCHES:
                norm = normalize_branch_name(name)
                if norm and norm not in seen:
                    seen.add(norm)
                    names.append(norm)
        return names

    selected_norm = {normalize_branch_name(b) for b in (selected_branches or set()) if normalize_branch_name(b)}
    eff_rows = iter_effective_payroll_rows(
        session,
        month,
        category=category,
        selected_branches=selected_norm or None,
        active_only=True,
    )

    grouped: dict[tuple[str, str], dict] = {}
    start, end = month_range(month)
    for eff in eff_rows:
        branch = normalize_branch_name(eff.get("branch"))
        if not branch or _is_invalid_branch_value(branch):
            continue
        cat = "pilot" if str(eff.get("category") or "").strip() == "pilot" else "normal"
        key = (branch, cat)
        row = grouped.setdefault(key, _empty_row(branch, cat))
        emp_id = int(eff.get("employee_id") or 0)
        if emp_id in row["emps"]:
            continue
        row["emps"].add(emp_id)
        row["net"] += float(eff.get("net_salary") or 0.0)
        row["comm"] += float(eff.get("commission") or 0.0)
        row["fellow"] += float(eff.get("fellowship") or 0.0)
        row["ins"] += float(eff.get("insurance") or 0.0)
        row["total_due"] += float(eff.get("total_due") or 0.0)
        row["total_due_with_commission"] += float(eff.get("total_due_with_commission") or 0.0)
        st = (eff.get("salary_type") or "").strip()
        if st == "فيزا":
            row["visa"].add(emp_id)
        elif st == "فوري":
            row["fawry"].add(emp_id)
        else:
            row["manual"].add(emp_id)

        # Match payroll screen logic for advances source.
        cat_for_sum = "pilot" if cat == "pilot" else "normal"
        daily_q = select(func.coalesce(func.sum(Advance.amount), 0.0)).where(
            Advance.employee_id == emp_id,
            Advance.day >= start,
            Advance.day < end,
            Advance.kind == "daily",
            (Advance.category == cat_for_sum) if cat_for_sum == "pilot" else or_(Advance.category == 'normal', Advance.category.is_(None), Advance.category == ''),
        )
        day20_q = select(func.coalesce(func.sum(Advance.amount), 0.0)).where(
            Advance.employee_id == emp_id,
            Advance.day >= start,
            Advance.day < end,
            Advance.kind == "day20",
            (Advance.category == cat_for_sum) if cat_for_sum == "pilot" else or_(Advance.category == 'normal', Advance.category.is_(None), Advance.category == ''),
        )
        row["adv_daily"] += float(session.execute(daily_q).scalar_one() or 0.0)
        row["adv_day20"] += float(session.execute(day20_q).scalar_one() or 0.0)

    target_branches = selected_norm or set(_session_master_branches())
    default_cat = "pilot" if category == "pilot" else "normal"
    for branch in sorted(target_branches):
        if not branch or _is_invalid_branch_value(branch):
            continue
        has_any_row = any(br == branch for (br, _cat) in grouped.keys())
        if not has_any_row:
            grouped[(branch, default_cat)] = _empty_row(branch, default_cat)

    rows = list(grouped.values())
    rows.sort(key=lambda d: (d["branch"], 0 if d["category"] == "normal" else 1))
    return rows

def aggregate_effective_payroll_by_branch(session: Session, month: str, category: str | None = None, selected_branches: set[str] | None = None) -> dict[str, dict]:
    rows = iter_effective_payroll_rows(session, month, category=category, selected_branches=selected_branches, active_only=True)
    agg: dict[str, dict] = {}
    for eff in rows:
        br = eff["branch"]
        d = agg.setdefault(br, {"emps": set(), "net": 0.0, "comm": 0.0, "fellow": 0.0, "ins": 0.0, "visa": set(), "fawry": set(), "manual": set(), "total_due": 0.0, "total_due_with_commission": 0.0})
        emp_id = eff["employee_id"]
        d["emps"].add(emp_id)
        d["net"] += eff["net_salary"]
        d["comm"] += eff["commission"]
        d["fellow"] += eff["fellowship"]
        d["ins"] += eff["insurance"]
        d["total_due"] += eff["total_due"]
        d["total_due_with_commission"] += eff["total_due_with_commission"]
        st = eff["salary_type"]
        if st == "فيزا":
            d["visa"].add(emp_id)
        elif st == "فوري":
            d["fawry"].add(emp_id)
        else:
            d["manual"].add(emp_id)
    return agg

# ---------------------------
# Optional Email Notifications
# ---------------------------
import os, json as _json, smtplib as _smtplib, ssl as _ssl
from email.message import EmailMessage as _EmailMessage

def send_email_notification(subject: str, body: str) -> bool:
    """Send an email notification if SMTP is configured.
    Reads config from ./config.json (same folder as main.py). Safe no-op if disabled/missing.
    Expected config:
      {
        "email_notifications": {
          "enabled": false,
          "smtp_host": "smtp.gmail.com",
          "smtp_port": 587,
          "username": "user@example.com",
          "password": "app_password",
          "from": "user@example.com",
          "to": ["to@example.com"]
        }
      }
    """
    try:
        cfg_path = os.path.join(os.getcwd(), "config.json")
        if not os.path.exists(cfg_path):
            return False
        cfg = _json.load(open(cfg_path, "r", encoding="utf-8"))
        ecfg = (cfg or {}).get("email_notifications") or {}
        if not ecfg.get("enabled"):
            return False
        host = str(ecfg.get("smtp_host") or "").strip()
        port = int(ecfg.get("smtp_port") or 587)
        user = str(ecfg.get("username") or "").strip()
        pwd = str(ecfg.get("password") or "").strip()
        from_addr = str(ecfg.get("from") or user).strip()
        tos = ecfg.get("to") or []
        if isinstance(tos, str):
            tos = [tos]
        tos = [t.strip() for t in tos if str(t).strip()]
        if not (host and user and pwd and from_addr and tos):
            return False

        msg = _EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = ", ".join(tos)
        msg.set_content(body)

        if port == 465:
            context = _ssl.create_default_context()
            with _smtplib.SMTP_SSL(host, port, context=context, timeout=20) as s:
                s.login(user, pwd)
                s.send_message(msg)
        else:
            with _smtplib.SMTP(host, port, timeout=20) as s:
                s.ehlo()
                try:
                    s.starttls(context=_ssl.create_default_context())
                    s.ehlo()
                except Exception:
                    pass
                s.login(user, pwd)
                s.send_message(msg)
        return True
    except Exception:
        return False

#test
