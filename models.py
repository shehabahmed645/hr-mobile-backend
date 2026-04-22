
from __future__ import annotations
from datetime import date, datetime
from sqlalchemy import (
    String, Integer, Float, Date, DateTime, Boolean, ForeignKey, UniqueConstraint, create_engine
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

class Sequence(Base):
    __tablename__ = "sequences"
    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)

class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    national_id: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    birth_place: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # --- New: حديث سن + النوع + العمر ---
    is_young: Mapped[bool] = mapped_column(Boolean, default=False)  # حديث سن
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)  # ذكر/أنثى
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_ideal: Mapped[bool] = mapped_column(Boolean, default=False)
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    hire_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)

    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    health_cert_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    health_cert_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    requires_health_cert: Mapped[bool] = mapped_column(Boolean, default=True)
    # تاريخ انتهاء البطاقة الشخصية (اختياري)
    national_id_end: Mapped[date | None] = mapped_column(Date, nullable=True)

    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    id_front_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    id_back_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    insurance: Mapped[str] = mapped_column(String(30), default="غير مؤمن عليه")  # "مؤمن عليه" / "غير مؤمن عليه"

    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)

    health_cert_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    health_cert_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    # تاريخ انتهاء البطاقة الشخصية (اختياري)
    national_id_end: Mapped[date | None] = mapped_column(Date, nullable=True)

    salary: Mapped[float] = mapped_column(Float, default=0.0)
    salary_type: Mapped[str] = mapped_column(String(20), default="مانوال")  # فيزا/مانوال/فوري

    photo_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    id_front_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    id_back_path: Mapped[str | None] = mapped_column(String(400), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    attendances: Mapped[list["Attendance"]] = relationship(back_populates="employee", cascade="all, delete-orphan")
    advances: Mapped[list["Advance"]] = relationship(back_populates="employee", cascade="all, delete-orphan")



class EmployeeStatusHistory(Base):
    __tablename__ = "employee_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    old_is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    new_is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    employee: Mapped["Employee"] = relationship()

class Attendance(Base):
    __tablename__ = "attendance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    category: Mapped[str] = mapped_column(String(10), default="normal", index=True)

    check_in: Mapped[str | None] = mapped_column(String(10), nullable=True)
    check_out: Mapped[str | None] = mapped_column(String(10), nullable=True)

    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
    absent: Mapped[bool] = mapped_column(Boolean, default=False)

    employee: Mapped["Employee"] = relationship(back_populates="attendances")

    __table_args__ = (UniqueConstraint("employee_id", "day", name="uq_attendance_emp_day"),)

class Advance(Base):
    __tablename__ = "advances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)
    category: Mapped[str] = mapped_column(String(10), default="normal", index=True)

    kind: Mapped[str] = mapped_column(String(20), index=True)  # "daily" or "day20"
    day: Mapped[date] = mapped_column(Date, index=True)

    amount: Mapped[float] = mapped_column(Float, default=0.0)
    installment_deduction: Mapped[float] = mapped_column(Float, default=0.0)  # خصم قسط يدوي
    commission: Mapped[float] = mapped_column(Float, default=0.0)  # للـ فوري

    note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    employee: Mapped["Employee"] = relationship(back_populates="advances")

class PayrollRun(Base):
    __tablename__ = "payroll_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    branch: Mapped[str] = mapped_column(String(100), index=True)
    category: Mapped[str] = mapped_column(String(10), default="normal", index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class PayrollLine(Base):
    __tablename__ = "payroll_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payroll_run_id: Mapped[int] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    category: Mapped[str] = mapped_column(String(10), default="normal", index=True)

    days_worked: Mapped[float] = mapped_column(Float, default=0.0)
    app_days: Mapped[float] = mapped_column(Float, default=0.0)
    deduction_days: Mapped[float] = mapped_column(Float, default=0.0)  # خصومات (بالأيام)
    insurance_percent: Mapped[float] = mapped_column(Float, default=0.0)  # نسبة التأمين (٪)

    insurance_deduction: Mapped[float] = mapped_column(Float, default=0.0)  # يدوي
    fellowship_manual: Mapped[float] = mapped_column(Float, default=0.0)  # يدوي
    fellowship_manual_enabled: Mapped[int] = mapped_column(Integer, default=0)  # 0=المنطق التلقائي، 1=تعديل يدوي
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # computed stored snapshot
    base_salary: Mapped[float] = mapped_column(Float, default=0.0)
    advances_total: Mapped[float] = mapped_column(Float, default=0.0)
    app_amount: Mapped[float] = mapped_column(Float, default=0.0)
    fellowship: Mapped[float] = mapped_column(Float, default=0.0)
    commission: Mapped[float] = mapped_column(Float, default=0.0)
    commission_manual: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)  # تعديل يدوي لعمولة فوري (اختياري)
    net_salary: Mapped[float] = mapped_column(Float, default=0.0)
    total_due: Mapped[float] = mapped_column(Float, default=0.0)
    total_due_with_commission: Mapped[float] = mapped_column(Float, default=0.0)
    payment_type_snapshot: Mapped[str | None] = mapped_column(String(20), nullable=True)
    branch_snapshot: Mapped[str | None] = mapped_column(String(100), nullable=True)
    employee_branch_snapshot: Mapped[str | None] = mapped_column(String(100), nullable=True)
    job_title_snapshot: Mapped[str | None] = mapped_column(String(100), nullable=True)
    employee_active_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snapshot_locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    commission_manual: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)  # تعديل يدوي لعمولة فوري (اختياري)


class CarriedLoan(Base):
    __tablename__ = "carried_loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)
    created_month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    category: Mapped[str] = mapped_column(String(10), default="normal", index=True)
    original_amount: Mapped[float] = mapped_column(Float, default=0.0)
    remaining_balance: Mapped[float] = mapped_column(Float, default=0.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship()

class CarriedLoanInstallment(Base):
    __tablename__ = "carried_loan_installments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("carried_loans.id"), index=True)
    month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    loan: Mapped["CarriedLoan"] = relationship()

    __table_args__ = (UniqueConstraint("loan_id", "month", name="uq_carried_loan_month"),)


class PilotOrdersIncentive(Base):
    """حافز الطيارين/مندوب التوصيل (أوردرات) — مستقل عن المرتبات والسلف."""

    __tablename__ = "pilot_orders_incentive"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # period info
    month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    period_day: Mapped[int] = mapped_column(Integer, index=True)  # 15 or 30

    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)

    orders_count: Mapped[int] = mapped_column(Integer, default=0)
    order_value: Mapped[float] = mapped_column(Float, default=10.0)

    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship()

    __table_args__ = (UniqueConstraint("month", "period_day", "employee_id", name="uq_orders_period_emp"),)





class PayrollBranchMonthLock(Base):
    __tablename__ = "payroll_branch_month_locks"
    branch: Mapped[str] = mapped_column(String(100), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    locked_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    locked_by: Mapped[str] = mapped_column(String(80), nullable=True)


# -----------------------------
# Month Locks (قفل الشهر)
# -----------------------------
class MonthLock(Base):
    __tablename__ = "month_locks"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

# -----------------------------
# Uniform (المخزن + صرف اليوني فورم)
# -----------------------------

class UniformItem(Base):
    __tablename__ = "uniform_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)

    stock: Mapped["UniformStock"] = relationship(back_populates="item", uselist=False)
    issues: Mapped[list["UniformIssue"]] = relationship(back_populates="item")


class UniformStock(Base):
    __tablename__ = "uniform_stock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("uniform_items.id"), unique=True, index=True)
    opening_qty: Mapped[int] = mapped_column(Integer, default=0)  # رصيد أول المدة (لا يُخصم منه)
    variable_qty: Mapped[int] = mapped_column(Integer, default=0)  # الرصيد المتغير (يُخصم منه)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)  # سعر القطعة
    qty: Mapped[int] = mapped_column(Integer, default=0)  # (متوافق قديمًا) إجمالي = opening+variable
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    item: Mapped["UniformItem"] = relationship(back_populates="stock")


class UniformIssue(Base):
    __tablename__ = "uniform_issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    received_date: Mapped[date] = mapped_column(Date, default=date.today)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("uniform_items.id"), index=True)
    qty: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    total_price: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship()
    item: Mapped["UniformItem"] = relationship(back_populates="issues")


# -----------------------------
# Users / Roles / Settings
# -----------------------------

class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(1000), default="")

class Branch(Base):
    __tablename__ = "branches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)



class WorkForm(Base):
    """Store uploaded work templates/forms (PDF/Images/Docs)."""
    __tablename__ = "work_forms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    original_filename: Mapped[str] = mapped_column(String(300), default="")
    stored_path: Mapped[str] = mapped_column(String(600), default="")  # absolute or app-relative path
    notes: Mapped[str] = mapped_column(String(600), default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(30), default="superadmin")  # superadmin/hr/admin
    permissions_json: Mapped[str] = mapped_column(String(2000), default="")  # JSON optional
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UnionFundTransaction(Base):
    __tablename__ = "union_fund_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("employees.id"), nullable=True, index=True)
    employee_code: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    employee_name: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    branch: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)

    spend_item: Mapped[str] = mapped_column(String(300), default="")
    spend_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    amount: Mapped[float] = mapped_column(Float, default=0.0)
    attachment_path: Mapped[str | None] = mapped_column(String(600), nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    employee: Mapped[Employee | None] = relationship("Employee", lazy="joined")
class UnionFundContribution(Base):
    """Monthly incoming amounts to the Union Fund (رصيد شهري لكل فرع + الدعم)."""
    __tablename__ = "union_fund_contributions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    branch: Mapped[str] = mapped_column(String(120), index=True)  # branch name or "الدعم"
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("month", "branch", name="uq_unionfund_contrib_month_branch"),)



class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    full_name: Mapped[str] = mapped_column(String(200), default="", index=True)
    job_title: Mapped[str] = mapped_column(String(200), default="", index=True)
    expected_salary: Mapped[float] = mapped_column(Float, default=0.0)
    currently_working: Mapped[bool] = mapped_column(Boolean, default=False)

    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    birth_place: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_ideal: Mapped[bool] = mapped_column(Boolean, default=False)
    national_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    address: Mapped[str] = mapped_column(String(400), default="")

    military_status: Mapped[str] = mapped_column(String(120), default="")
    insured: Mapped[bool] = mapped_column(Boolean, default=False)
    insurance_number: Mapped[str] = mapped_column(String(60), default="")

    qualification_name: Mapped[str] = mapped_column(String(200), default="")
    education_institution: Mapped[str] = mapped_column(String(200), default="")  # الجامعة/المدرسة
    faculty_or_school: Mapped[str] = mapped_column(String(200), default="")     # الكلية/القسم
    graduation_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    courses: Mapped[str] = mapped_column(String(2000), default="")  # متعدد الأسطر

    # Interview / recommendation
    interview_datetime: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    recommended_branch: Mapped[str] = mapped_column(String(120), default="", index=True)
    interview_result: Mapped[str] = mapped_column(String(20), default="")  # يصلح/لا يصلح
    interview_notes: Mapped[str] = mapped_column(String(2000), default="")

    # Hiring approval after evaluation
    hire_approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    hire_approval_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Attachments (ID images)
    id_front_path: Mapped[str | None] = mapped_column(String(600), nullable=True)
    id_back_path: Mapped[str | None] = mapped_column(String(600), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CandidateExperience(Base):
    __tablename__ = "candidate_experiences"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    candidate_id: Mapped[int] = mapped_column(Integer, ForeignKey("candidates.id"), index=True)

    workplace: Mapped[str] = mapped_column(String(250), default="")
    duration: Mapped[str] = mapped_column(String(120), default="")  # مدة الخبرة (نص)
    salary: Mapped[float] = mapped_column(Float, default=0.0)
    leaving_reason: Mapped[str] = mapped_column(String(500), default="")

    candidate: Mapped["Candidate"] = relationship("Candidate", backref="experiences")


# =========================
# Tips (البقشيش) Module
# =========================
from sqlalchemy import UniqueConstraint

class TipsBranchBudget(Base):
    __tablename__ = "tips_branch_budgets"
    __table_args__ = (
        UniqueConstraint("branch", "year", "month", name="uq_tips_branch_budget"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    month: Mapped[int] = mapped_column(Integer, index=True)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    point_value: Mapped[float] = mapped_column(Float, default=0.0)  # قيمة البنط الواحد (اختياري)

class TipsRolePointSetting(Base):
    __tablename__ = "tips_role_point_settings"
    __table_args__ = (
        UniqueConstraint("role", "year", "month", name="uq_tips_role_points"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role: Mapped[str] = mapped_column(String(120), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    month: Mapped[int] = mapped_column(Integer, index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)

class TipsEmployeeAdvance(Base):
    __tablename__ = "tips_employee_advances"
    __table_args__ = (
        UniqueConstraint("employee_code", "year", "month", name="uq_tips_emp_adv"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_code: Mapped[str] = mapped_column(String(20), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    month: Mapped[int] = mapped_column(Integer, index=True)
    advance_amount: Mapped[float] = mapped_column(Float, default=0.0)  # سلفة من التبس تخصم من المستحق



class TrainingCourse(Base):
    __tablename__ = "training_courses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    validity_months: Mapped[int] = mapped_column(Integer, default=0)  # 0 = no expiry
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class EmployeeTraining(Base):
    __tablename__ = "employee_training"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("training_courses.id"), nullable=False)
    completed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship("Employee")
    course: Mapped["TrainingCourse"] = relationship("TrainingCourse")

    __table_args__ = (UniqueConstraint("employee_id","course_id", name="uq_employee_course"),)

class EmployeeEvaluation(Base):
    __tablename__ = "employee_evaluations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    service_quality: Mapped[int] = mapped_column(Integer, default=0)  # /25
    hygiene_safety: Mapped[int] = mapped_column(Integer, default=0)  # /25
    teamwork: Mapped[int] = mapped_column(Integer, default=0)        # /20
    punctuality: Mapped[int] = mapped_column(Integer, default=0)     # /15
    supervisor: Mapped[int] = mapped_column(Integer, default=0)      # /15
    notes: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship("Employee")
    __table_args__ = (UniqueConstraint("employee_id","month", name="uq_employee_eval_month"),)

    @property
    def total_score(self) -> int:
        return int(self.service_quality + self.hygiene_safety + self.teamwork + self.punctuality + self.supervisor)



class ExpatApartment(Base):
    __tablename__ = "expat_apartments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment_name: Mapped[str] = mapped_column(String(200), index=True)
    branch: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str | None] = mapped_column(String(400), nullable=True)
    owner_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    owner_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    monthly_rent: Mapped[float] = mapped_column(Float, default=0.0)
    capacity: Mapped[int] = mapped_column(Integer, default=0)
    bed_count: Mapped[int] = mapped_column(Integer, default=0)
    monthly_electricity: Mapped[float] = mapped_column(Float, default=0.0)
    monthly_water: Mapped[float] = mapped_column(Float, default=0.0)
    monthly_gas: Mapped[float] = mapped_column(Float, default=0.0)
    monthly_internet: Mapped[float] = mapped_column(Float, default=0.0)
    contract_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_end_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    contract_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(600), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    contents: Mapped[list["ExpatApartmentContent"]] = relationship(
        back_populates="apartment", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["ExpatApartmentAssignment"]] = relationship(
        back_populates="apartment", cascade="all, delete-orphan", foreign_keys="ExpatApartmentAssignment.apartment_id"
    )
    attachments: Mapped[list["ExpatApartmentAttachment"]] = relationship(
        back_populates="apartment", cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint("apartment_name", "branch", name="uq_expat_apartment_branch_name"),)


class ExpatApartmentContent(Base):
    __tablename__ = "expat_apartment_contents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("expat_apartments.id"), index=True)
    item_name: Mapped[str] = mapped_column(String(200), index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    estimated_value: Mapped[float] = mapped_column(Float, default=0.0)
    condition_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(600), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    apartment: Mapped["ExpatApartment"] = relationship(back_populates="contents")


class ExpatApartmentAssignment(Base):
    __tablename__ = "expat_apartment_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("expat_apartments.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    transfer_from_apartment_id: Mapped[int | None] = mapped_column(ForeignKey("expat_apartments.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(600), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    apartment: Mapped["ExpatApartment"] = relationship(foreign_keys=[apartment_id], back_populates="assignments")
    transfer_from_apartment: Mapped["ExpatApartment | None"] = relationship(foreign_keys=[transfer_from_apartment_id])
    employee: Mapped["Employee"] = relationship("Employee")

class ExpatApartmentAttachment(Base):
    __tablename__ = "expat_apartment_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("expat_apartments.id"), index=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(600), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    apartment: Mapped["ExpatApartment"] = relationship(back_populates="attachments")

class EmployeeIncident(Base):
    __tablename__ = "employee_incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, default=date.today)
    incident_type: Mapped[str] = mapped_column(String(50), default="ملاحظة")
    severity: Mapped[int] = mapped_column(Integer, default=1)  # 1-5
    action_taken: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    employee: Mapped["Employee"] = relationship("Employee")

