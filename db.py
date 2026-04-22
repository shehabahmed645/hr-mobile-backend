from __future__ import annotations
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from models import Base, Sequence, Employee, EmployeeStatusHistory, UniformItem, UniformStock, MonthLock, User, Branch, Task, AppSetting, UnionFundTransaction, UnionFundContribution, Candidate, CandidateExperience, TrainingCourse, EmployeeTraining, EmployeeEvaluation, EmployeeIncident
import sqlite3
import hashlib
import base64
import secrets
from datetime import datetime

import os
from pathlib import Path

def resolve_db_path(db_filename: str = "hr.db") -> str:
    """Resolve a stable DB location (Windows).

    Priority:
    1) HR_APP_DB env var (explicit override)
    2) Local ./hr.db (for backward compatibility / portable runs)
    3) %LOCALAPPDATA%\HRApp\hr.db (stable across versions; recommended)

    One-time migration:
    - If a local DB exists and the stable DB doesn't, copy local -> stable once.
    """
    override = os.environ.get("HR_APP_DB")
    if override:
        return override

    local = Path(db_filename)

    # Prefer LocalAppData (AppData\Local) to avoid roaming/profile sync.
    try:
        profile = os.environ.get("HR_APP_PROFILE", "HRApp")
        base = Path(os.environ.get("LOCALAPPDATA", os.environ.get("APPDATA", ".")))
        appdir = base / profile
        appdir.mkdir(parents=True, exist_ok=True)
        stable = appdir / db_filename
    except Exception:
        stable = local

    # one-time migration: if user has local DB but stable doesn't, copy it
    try:
        if local.exists() and not stable.exists() and stable != local:
            stable.write_bytes(local.read_bytes())
    except Exception:
        pass

    # Prefer stable DB if available; avoid splitting data across extracted versions
    if stable.exists():
        return str(stable)

    if local.exists():
        # migrate local -> stable and use stable
        try:
            if stable != local:
                stable.write_bytes(local.read_bytes())
                return str(stable)
        except Exception:
            pass
        return str(local)

    return str(stable)
    if local.exists():
        # migrate local -> stable and use stable
        try:
            if stable != local:
                stable.write_bytes(local.read_bytes())
                return str(stable)
        except Exception:
            pass
        return str(local)

    # last resort: try to locate an existing hr.db in user's Downloads (previous extracted versions)
    try:
        home = Path(os.environ.get("USERPROFILE", ""))
        dl = home / "Downloads"
        candidates = []
        if dl.exists():
            for p in dl.rglob(db_filename):
                # avoid huge traversal by limiting depth
                try:
                    if len(p.relative_to(dl).parts) > 4:
                        continue
                except Exception:
                    pass
                if p.is_file():
                    candidates.append(p)
        if candidates:
            candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            best = candidates[0]
            # copy to stable for future
            try:
                if stable != best and not stable.exists():
                    stable.write_bytes(best.read_bytes())
            except Exception:
                pass
            return str(stable if stable.exists() else best)
    except Exception:
        pass

    return str(stable)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return base64.b64encode(salt + dk).decode("ascii")

def verify_password(password: str, stored: str) -> bool:
    stored = (stored or "").strip()
    if not stored:
        return False
    # Backward compatibility with older plain-text mobile passwords.
    if stored == password:
        return True
    try:
        raw = base64.b64decode(stored.encode("ascii"))
        salt, dk = raw[:16], raw[16:]
        dk2 = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
        return secrets.compare_digest(dk, dk2)
    except Exception:
        return False

def ensure_schema(db_path: str):
    """Lightweight migration for SQLite: add missing columns if database already exists."""
    con = sqlite3.connect(db_path)
    try:
        cur = con.cursor()

        # If employees table doesn't exist yet, it's a fresh DB.
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employees'")
        if not cur.fetchone():
            return  # SQLAlchemy will create tables via create_all


        
        
        # --- employees: add optional fields if missing
        cur.execute("PRAGMA table_info(employees)")
        emp_cols = {row[1] for row in cur.fetchall()}
        if "birth_place" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN birth_place TEXT")
            except Exception:
                pass
        if "is_ideal" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN is_ideal INTEGER DEFAULT 0")
            except Exception:
                pass

        if "is_young" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN is_young INTEGER DEFAULT 0")
            except Exception:
                pass
        if "gender" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN gender TEXT")
            except Exception:
                pass
        if "age" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN age INTEGER")
            except Exception:
                pass
        if "requires_health_cert" not in emp_cols:
            try:
                cur.execute("ALTER TABLE employees ADD COLUMN requires_health_cert INTEGER DEFAULT 1")
                cur.execute("UPDATE employees SET requires_health_cert = 1 WHERE requires_health_cert IS NULL")
            except Exception:
                pass
        # Note: national_id nullability/unique constraints can't be altered safely in-place in SQLite.
        # We handle optional NID at the app level by generating a unique placeholder when left blank.

        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit_log'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE audit_log ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "created_at TEXT,"
                "username TEXT,"
                "action TEXT,"
                "month TEXT,"
                "branch TEXT,"
                "details TEXT"
                ")"
            )
        else:
            # Older versions may have a different schema (e.g. ts/entity), or missing columns.
            # Add missing columns without touching existing data.
            cur.execute("PRAGMA table_info(audit_log)")
            cols = {row[1] for row in cur.fetchall()}

            # New canonical columns
            if "created_at" not in cols:
                try:
                    cur.execute("ALTER TABLE audit_log ADD COLUMN created_at TEXT")
                except Exception:
                    pass
            for col in ("username", "action", "month", "branch", "details"):
                if col not in cols:
                    try:
                        cur.execute(f"ALTER TABLE audit_log ADD COLUMN {col} TEXT")
                    except Exception:
                        pass

            # Some very old tables used `ts` instead of `created_at`
            if "ts" in cols and "created_at" in cols:
                # Backfill created_at from ts if created_at is empty
                try:
                    cur.execute("UPDATE audit_log SET created_at = COALESCE(created_at, ts) WHERE created_at IS NULL")
                except Exception:
                    pass
        # --- month_locks table (if missing)


        # --- training_courses / employee_training (Training & Certification)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='training_courses'")
        if not cur.fetchone():
            # New canonical schema (safe for future)
            cur.execute(
                "CREATE TABLE training_courses ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "name TEXT UNIQUE NOT NULL,"
                "description TEXT DEFAULT '',"
                "validity_months INTEGER DEFAULT 0,"
                "is_required INTEGER DEFAULT 0,"
                "created_at TEXT DEFAULT (datetime('now'))"
                ")"
            )
        else:
            # Migrate older schemas without touching existing rows
            cur.execute("PRAGMA table_info(training_courses)")
            cols = {row[1] for row in cur.fetchall()}
            if "description" not in cols:
                try: cur.execute("ALTER TABLE training_courses ADD COLUMN description TEXT DEFAULT ''")
                except Exception: pass
            if "validity_months" not in cols:
                try: cur.execute("ALTER TABLE training_courses ADD COLUMN validity_months INTEGER DEFAULT 0")
                except Exception: pass
                # Backfill from old column if present
                if "valid_months" in cols:
                    try: cur.execute("UPDATE training_courses SET validity_months = COALESCE(validity_months, valid_months)")
                    except Exception: pass
            if "is_required" not in cols:
                try: cur.execute("ALTER TABLE training_courses ADD COLUMN is_required INTEGER DEFAULT 0")
                except Exception: pass
                if "mandatory" in cols:
                    try: cur.execute("UPDATE training_courses SET is_required = COALESCE(is_required, mandatory)")
                    except Exception: pass
            if "created_at" not in cols:
                try: cur.execute("ALTER TABLE training_courses ADD COLUMN created_at TEXT DEFAULT (datetime('now'))")
                except Exception: pass

        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employee_training'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE employee_training ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "employee_id INTEGER NOT NULL,"
                "course_id INTEGER NOT NULL,"
                "completed_on TEXT,"
                "expires_on TEXT,"
                "notes TEXT DEFAULT '',"
                "created_at TEXT DEFAULT (datetime('now')),"
                "FOREIGN KEY(employee_id) REFERENCES employees(id),"
                "FOREIGN KEY(course_id) REFERENCES training_courses(id)"
                ")"
            )
            cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_emp ON employee_training(employee_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_course ON employee_training(course_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_exp ON employee_training(expires_on)")
        else:
            cur.execute("PRAGMA table_info(employee_training)")
            cols = {row[1] for row in cur.fetchall()}
            # Add new canonical columns if missing
            if "completed_on" not in cols:
                try: cur.execute("ALTER TABLE employee_training ADD COLUMN completed_on TEXT")
                except Exception: pass
                if "completed_date" in cols:
                    try: cur.execute("UPDATE employee_training SET completed_on = COALESCE(completed_on, completed_date)")
                    except Exception: pass
            if "expires_on" not in cols:
                try: cur.execute("ALTER TABLE employee_training ADD COLUMN expires_on TEXT")
                except Exception: pass
                if "expiry_date" in cols:
                    try: cur.execute("UPDATE employee_training SET expires_on = COALESCE(expires_on, expiry_date)")
                    except Exception: pass
            if "notes" not in cols:
                try: cur.execute("ALTER TABLE employee_training ADD COLUMN notes TEXT DEFAULT ''")
                except Exception: pass
            if "created_at" not in cols:
                try: cur.execute("ALTER TABLE employee_training ADD COLUMN created_at TEXT DEFAULT (datetime('now'))")
                except Exception: pass
            # Indexes (idempotent)
            try: cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_emp ON employee_training(employee_id)")
            except Exception: pass
            try: cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_course ON employee_training(course_id)")
            except Exception: pass
            try: cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_training_exp ON employee_training(expires_on)")
            except Exception: pass

# --- employee_evaluations (Performance)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employee_evaluations'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE employee_evaluations ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "employee_id INTEGER,"
                "month TEXT,"
                "service_quality INTEGER DEFAULT 0,"
                "hygiene_safety INTEGER DEFAULT 0,"
                "teamwork INTEGER DEFAULT 0,"
                "punctuality INTEGER DEFAULT 0,"
                "supervisor TEXT,"
                "notes TEXT,"
                "created_at TEXT DEFAULT (datetime('now')),"
                "FOREIGN KEY(employee_id) REFERENCES employees(id)"
                ")"
            )
            cur.execute("CREATE INDEX IF NOT EXISTS ix_eval_month ON employee_evaluations(month)")
            # NOTE: removed invalid index on non-existent column 'branch' in employee_evaluations
            cur.execute("CREATE INDEX IF NOT EXISTS ix_eval_emp ON employee_evaluations(employee_id)")

        # --- employee_incidents (Incidents & Discipline)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employee_incidents'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE employee_incidents ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "employee_id INTEGER,"
                "occurred_on TEXT,"
                "incident_type TEXT,"
                "severity INTEGER DEFAULT 1,"
                "action_taken TEXT,"
                "notes TEXT,"
                "created_at TEXT DEFAULT (datetime('now')),"
                "FOREIGN KEY(employee_id) REFERENCES employees(id)"
                ")"
            )
            cur.execute("CREATE INDEX IF NOT EXISTS ix_inc_occ ON employee_incidents(occurred_on)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_inc_emp ON employee_incidents(employee_id)")


        # ---- Backward compatible migrations (older DBs may miss columns) ----
        def _table_cols(table: str) -> set[str]:
            cur.execute(f"PRAGMA table_info({table})")
            return {r[1] for r in cur.fetchall()}

        # employee_evaluations: support older columns (service/hygiene)
        if 'employee_evaluations' in {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            cols = _table_cols('employee_evaluations')
            # add new columns if missing
            for col_def, legacy in [
                ("service_quality INTEGER DEFAULT 0", 'service'),
                ("hygiene_safety INTEGER DEFAULT 0", 'hygiene'),
                ("teamwork INTEGER DEFAULT 0", None),
                ("punctuality INTEGER DEFAULT 0", None),
                ("supervisor TEXT", None),
                ("notes TEXT", None),
                ("created_at TEXT DEFAULT (datetime('now'))", None),
            ]:
                col_name = col_def.split()[0]
                if col_name not in cols:
                    cur.execute(f"ALTER TABLE employee_evaluations ADD COLUMN {col_def}")
                    cols.add(col_name)
                # backfill from legacy columns when available
                if legacy and legacy in cols:
                    cur.execute(f"UPDATE employee_evaluations SET {col_name} = COALESCE({col_name}, {legacy})")

        # employee_incidents: support older column incident_date
        if 'employee_incidents' in {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            cols = _table_cols('employee_incidents')
            if 'occurred_on' not in cols:
                cur.execute("ALTER TABLE employee_incidents ADD COLUMN occurred_on TEXT")
                cols.add('occurred_on')
                if 'incident_date' in cols:
                    cur.execute("UPDATE employee_incidents SET occurred_on = COALESCE(occurred_on, incident_date)")
            for col_def in [
                "incident_type TEXT",
                "severity INTEGER DEFAULT 1",
                "action_taken TEXT",
                "notes TEXT",
                "created_at TEXT DEFAULT (datetime('now'))",
            ]:
                col_name = col_def.split()[0]
                if col_name not in cols:
                    cur.execute(f"ALTER TABLE employee_incidents ADD COLUMN {col_def}")

        # training_courses: ensure description exists (older DBs might miss it)
        if 'training_courses' in {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            cols = _table_cols('training_courses')
            for col_def in [
                "description TEXT",
                "validity_months INTEGER DEFAULT 0",
                "is_required INTEGER DEFAULT 0",
                "created_at TEXT DEFAULT (datetime('now'))",
            ]:
                col_name = col_def.split()[0]
                if col_name not in cols:
                    cur.execute(f"ALTER TABLE training_courses ADD COLUMN {col_def}")

        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='month_locks'")
        if not cur.fetchone():
            cur.execute("CREATE TABLE month_locks (month TEXT PRIMARY KEY, locked INTEGER DEFAULT 0, locked_at TEXT)")

        # --- employee_status_history (for resignation / activation tracking)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employee_status_history'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE employee_status_history ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "employee_id INTEGER,"
                "changed_at TEXT,"
                "old_is_active INTEGER,"
                "new_is_active INTEGER,"
                "note TEXT,"
                "FOREIGN KEY(employee_id) REFERENCES employees(id)"
                ")"
            )
            cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_status_emp ON employee_status_history(employee_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_emp_status_changed ON employee_status_history(changed_at)")



        # --- employees: older DBs may miss some attachment/contact columns
        cur.execute("PRAGMA table_info(employees)")
        existing = {row[1] for row in cur.fetchall()}
        wanted = {
            "address": "TEXT",
            "phone": "TEXT",
            "health_cert_start": "DATE",
            "health_cert_end": "DATE",
            "national_id_end": "DATE",
            "photo_path": "TEXT",
            "id_front_path": "TEXT",
            "id_back_path": "TEXT",
        }
        for col, typ in wanted.items():
            if col not in existing:
                cur.execute(f"ALTER TABLE employees ADD COLUMN {col} {typ}")

        # Ensure daily advances never carry commission (older versions may have stored it)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='advances'")
        if cur.fetchone():
            cur.execute("UPDATE advances SET commission = 0 WHERE kind = 'daily'")

        # --- payroll_lines: add newer columns if missing
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='payroll_lines'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(payroll_lines)")
            existing_pl = {row[1] for row in cur.fetchall()}
            wanted_pl = {
                "deduction_days": "INTEGER",
                "insurance_percent": "REAL",
                "commission_manual": "REAL",
                "fellowship_manual": "REAL",
                "fellowship_manual_enabled": "INTEGER",
                "payment_type_snapshot": "TEXT",
                "branch_snapshot": "TEXT",
                "employee_branch_snapshot": "TEXT",
                "job_title_snapshot": "TEXT",
                "employee_active_snapshot": "INTEGER",
                "snapshot_locked_at": "TEXT",
            }
            for col, typ in wanted_pl.items():
                if col not in existing_pl:
                    cur.execute(f"ALTER TABLE payroll_lines ADD COLUMN {col} {typ} DEFAULT 0")


        # --- category separation (normal/pilot) to prevent data mixing
        for table in ["attendance", "advances", "payroll_runs", "payroll_lines", "carried_loans"]:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
            if cur.fetchone():
                cur.execute(f"PRAGMA table_info({table})")
                cols = {row[1] for row in cur.fetchall()}
                if "category" not in cols:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN category TEXT DEFAULT 'normal'")
                # normalize null/empty to 'normal'
                cur.execute(f"UPDATE {table} SET category='normal' WHERE category IS NULL OR category=''")

        # --- union_fund_transactions table (صندوق الزمالة)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='union_fund_transactions'")
        if not cur.fetchone():
            cur.execute(
                "CREATE TABLE union_fund_transactions ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "employee_id INTEGER,"
                "employee_code TEXT,"
                "employee_name TEXT,"
                "branch TEXT,"
                "spend_item TEXT,"
                "spend_date DATE,"
                "event_date DATE,"
                "amount REAL DEFAULT 0,"
                "attachment_path TEXT,"
                "created_at TEXT,"
                "FOREIGN KEY(employee_id) REFERENCES employees(id)"
                ")"
            )
            cur.execute("CREATE INDEX IF NOT EXISTS ix_unionfund_empid ON union_fund_transactions(employee_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_unionfund_empname ON union_fund_transactions(employee_name)")


        # --- union_fund_contributions table (إضافة رصيد شهري لكل فرع + الدعم)
        # Stores monthly additions to the fund per branch (and a special 'الدعم' source).
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='union_fund_contributions'")
        if not cur.fetchone():
            cur.execute(
                """
                CREATE TABLE union_fund_contributions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    branch TEXT NOT NULL,
                    month TEXT NOT NULL,               -- e.g. '2026-03'
                    amount REAL NOT NULL DEFAULT 0,
                    notes TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

        # Unique (branch, month) so each branch has one row per month (update if needed).
        try:
            cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_unionfund_contrib_branch_month ON union_fund_contributions(branch, month)")
        except Exception:
            pass

        # Helpful index for reporting/analytics
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS ix_unionfund_contrib_branch ON union_fund_contributions(branch)")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_unionfund_contrib_month ON union_fund_contributions(month)")
        except Exception:
            pass

        # Ensure union_fund_transactions has branch index for fast filtering
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS ix_unionfund_tx_branch ON union_fund_transactions(branch)")
        except Exception:
            pass
        # --- users / settings tables
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
        if not cur.fetchone():
            cur.execute("""CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password_hash TEXT,
                role TEXT DEFAULT 'superadmin',
                permissions_json TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                created_at TEXT
            )""")
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='branches'")
        if not cur.fetchone():
            cur.execute("""CREATE TABLE branches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                is_active INTEGER DEFAULT 1
            )""")
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'")
        if not cur.fetchone():
            cur.execute("""CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                is_active INTEGER DEFAULT 1
            )""")
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='app_settings'")
        if not cur.fetchone():
            cur.execute("""CREATE TABLE app_settings (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            )""")

        # --- uniform_stock: opening/variable/price columns
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='uniform_stock'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(uniform_stock)")
            cols = {row[1] for row in cur.fetchall()}
            if "opening_qty" not in cols:
                cur.execute("ALTER TABLE uniform_stock ADD COLUMN opening_qty INTEGER DEFAULT 0")
            if "variable_qty" not in cols:
                cur.execute("ALTER TABLE uniform_stock ADD COLUMN variable_qty INTEGER DEFAULT 0")
            if "unit_price" not in cols:
                cur.execute("ALTER TABLE uniform_stock ADD COLUMN unit_price REAL DEFAULT 0")
            # keep legacy qty in sync
            try:
                cur.execute("UPDATE uniform_stock SET qty = COALESCE(opening_qty,0)+COALESCE(variable_qty,0)")
            except Exception:
                pass

        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='uniform_issues'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(uniform_issues)")
            cols = {row[1] for row in cur.fetchall()}
            if "unit_price" not in cols:
                cur.execute("ALTER TABLE uniform_issues ADD COLUMN unit_price REAL DEFAULT 0")
            if "total_price" not in cols:
                cur.execute("ALTER TABLE uniform_issues ADD COLUMN total_price REAL DEFAULT 0")

        # --- candidates: add optional fields if missing (for older DBs)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='candidates'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(candidates)")
            cand_cols = {row[1] for row in cur.fetchall()}
            cand_add = {
                'full_name': 'TEXT',
                'job_title': 'TEXT',
                'expected_salary': 'REAL DEFAULT 0',
                'currently_working': 'INTEGER DEFAULT 0',
                'birth_date': 'TEXT',
                'birth_place': 'TEXT',
                'is_ideal': 'INTEGER DEFAULT 0',
                'national_id': 'TEXT',
                'address': 'TEXT',
                'military_status': 'TEXT',
                'insured': 'INTEGER DEFAULT 0',
                'insurance_number': 'TEXT',
                'qualification_name': 'TEXT',
                'education_institution': 'TEXT',
                'faculty_or_school': 'TEXT',
                'graduation_date': 'TEXT',
                'courses': 'TEXT',
                'interview_datetime': 'TEXT',
                'recommended_branch': 'TEXT',
                'interview_result': 'TEXT',
                'interview_notes': 'TEXT',
                'hire_approved': 'INTEGER DEFAULT 0',
                'hire_approval_date': 'TEXT',
                'id_front_path': 'TEXT',
                'id_back_path': 'TEXT',
                'created_at': 'TEXT',
                'updated_at': 'TEXT',
            }
            for col, sqltype in cand_add.items():
                if col not in cand_cols:
                    try:
                        cur.execute(f"ALTER TABLE candidates ADD COLUMN {col} {sqltype}")
                    except Exception:
                        pass

        # --- expat apartments advanced fields / attachments
        try:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='expat_apartments'")
            if cur.fetchone():
                cur.execute("PRAGMA table_info(expat_apartments)")
                expat_cols = {row[1] for row in cur.fetchall()}
                expat_add = {
                    'capacity': 'INTEGER DEFAULT 0',
                    'bed_count': 'INTEGER DEFAULT 0',
                    'monthly_electricity': 'REAL DEFAULT 0',
                    'monthly_water': 'REAL DEFAULT 0',
                    'monthly_gas': 'REAL DEFAULT 0',
                    'monthly_internet': 'REAL DEFAULT 0',
                    'contract_start_date': 'TEXT',
                    'contract_end_date': 'TEXT',
                    'contract_notes': 'TEXT DEFAULT ""',
                }
                for col, sqltype in expat_add.items():
                    if col not in expat_cols:
                        try:
                            cur.execute(f"ALTER TABLE expat_apartments ADD COLUMN {col} {sqltype}")
                        except Exception:
                            pass
                try:
                    cur.execute("CREATE INDEX IF NOT EXISTS ix_expat_apartments_contract_end_date ON expat_apartments(contract_end_date)")
                except Exception:
                    pass
        except Exception:
            pass

        try:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='expat_apartment_attachments'")
            if not cur.fetchone():
                cur.execute("""CREATE TABLE expat_apartment_attachments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    apartment_id INTEGER,
                    title TEXT,
                    file_path TEXT,
                    file_type TEXT,
                    notes TEXT,
                    created_at TEXT,
                    FOREIGN KEY(apartment_id) REFERENCES expat_apartments(id)
                )""")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_expat_attachment_apartment_id ON expat_apartment_attachments(apartment_id)")
        except Exception:
            pass

        con.commit()
    finally:
        con.close()

def get_engine(db_path: str | None = None):
    dbp = db_path or resolve_db_path("hr.db")
    return create_engine(f"sqlite:///{dbp}", echo=False, future=True)

def init_db(engine=None, db_path: str | None = None):
    """Initialize DB and return a SQLAlchemy Session factory.

    Backward-compatible: older code calls init_db() with no args.
    Newer code may pass an engine explicitly.
    """
    if engine is None:
        engine = get_engine(db_path)
    dbp = db_path or resolve_db_path("hr.db")
    Base.metadata.create_all(engine)
    # Apply lightweight migrations if DB already existed
    ensure_schema(dbp)

    Session = sessionmaker(bind=engine, autoflush=False, future=True)
    with Session() as s:
        seq = s.get(Sequence, "employee_code")
        if not seq:
            s.add(Sequence(name="employee_code", value=0))
            s.commit()

        # Keep the global employee code sequence in sync with existing employees.
        try:
            max_num = 0
            rows = s.execute(select(Employee.code)).all()
            for (code,) in rows:
                if not code:
                    continue
                if code.upper().startswith("EMP"):
                    digits = "".join(ch for ch in code[3:] if ch.isdigit())
                    if digits:
                        max_num = max(max_num, int(digits))
            seq = s.get(Sequence, "employee_code")
            if seq and seq.value < max_num:
                seq.value = max_num
                s.commit()
        except Exception:
            pass

        
        # --- Seed branches (settings) and default users (no impact on existing data)
        try:
            # branches: if table is empty, seed from existing employee branches (and known defaults)
            existing_br = {row[0] for row in s.execute(select(Branch.name)).all()}
            if not existing_br:
                emp_br = {normalize_branch_name(b) for (b,) in s.execute(select(Employee.branch)).all() if b}
                defaults = {"الإدارة","افندينا المسلة","افندينا البحر","افندينا وسط البلد","ريزو","مطعم قارون","مركز التجهيز","فندق الهني داي","فندق قارون","التجمع","وسط البلد","المسلة"}
                for b in sorted((emp_br | defaults) - {""}):
                    s.add(Branch(name=b, is_active=True))
                s.commit()
        except Exception:
            pass

        try:
            # default users: create if none exist
            # NOTE: client requested default admin password = 1234
            if s.execute(select(User.id)).first() is None:
                s.add(User(username="admin", password_hash=hash_password("1234"), role="superadmin", created_at=datetime.utcnow()))
                s.add(User(username="hr", password_hash=hash_password("hr"), role="hr", created_at=datetime.utcnow()))
                s.add(User(username="ops", password_hash=hash_password("ops"), role="admin", created_at=datetime.utcnow()))
                s.commit()
        except Exception:
            pass

        # --- Seed uniform items (do not touch existing data)
        try:
            wanted = ['دي جاكت طيار افندينا  البحر', 'قميص اكسفورد', 'قميص كلاسيك(ابيض+لبني+نبيتي +اسود', 'بنطلون جملي ريزو', 'كرافت', 'جاكت شيف', 'جاكت افندينا تصوير', 'جاكت افندينا البحر', 'تي شيرت طيار ريزو نص', 'تي شيرت طيار افندينا نص رصاصي', 'تي شيرت  افندينا نص ازرق', 'تي شيرت  افندينا البحر نص رصاصي', 'تي شيرت  افندينا البحر كم رصاصي', 'تي شيرت ريزو بكم', 'تي شيرت رييزو نص', 'تي شيرت رييزو ويتر  نص اسود', 'تي شرت افندينا طيار رصاصي كم', 'تي شيرت قارون كحلي واحمر كم', 'مريلة ريزو ويتر اسود', 'تي شيرت ويتر ريزو نص رصاصي', 'كاب ازرق افندينا طيار', 'كاب ازرق ريزو', 'ابرون ويتر التجمع', 'ابرون ويتر افندينا', 'بدلة هاوس افندينا', 'بدلة هاوس قارون', 'بدلة هاوس مكتب السواح', 'مريلة  شيف', 'تي شيرت  ريزو كم بخط قديم', 'تي شيرت باص بوى ريزو  كم', 'تي شيرت استيور ريزو  كم', 'جاكت شيف قارون', 'تي شيرت افندينا كم ازرق', 'تي شيرت ريزو بكم باص بوي', 'تي شيرت البقالة نص ازرق', 'تي شيرت قارون نص كم', 'تي شيرت افندينا كم  رصاصي ياقه سودا', 'بيبونة سودا', 'كاب ريزو اسود', 'توك شيف', 'مريلة قارون', 'مريلة ريزو', 'بلوفر ريزو', 'بلوفر افندينا']
            existing = {row[0] for row in s.execute(select(UniformItem.name)).all()}
            for name in wanted:
                if name and name not in existing:
                    s.add(UniformItem(name=name))
            s.commit()

            # ensure stock row per item
            items = s.execute(select(UniformItem)).scalars().all()
            stock_item_ids = {row[0] for row in s.execute(select(UniformStock.item_id)).all()}
            for it in items:
                if it.id not in stock_item_ids:
                    s.add(UniformStock(item_id=it.id, qty=0))
            s.commit()
        except Exception:
            # never break app startup
            try:
                s.rollback()
            except Exception:
                pass

    return Session


def ensure_default_admin(Session) -> None:
    """Create default admin on first run if users table is empty.

    Username: admin
    Password: 1234
    Role: superadmin
    """
    try:
        with Session() as s:
            existing = s.execute(select(User).limit(1)).scalar_one_or_none()
            if existing:
                return
            ph = hash_password("1234")
            u = User(username="admin", password_hash=ph, role="superadmin", permissions_json="", is_active=True)
            s.add(u)
            s.commit()
    except Exception:
        # Do not block app startup if this fails
        pass


def ensure_admin_password_1234(Session) -> None:
    """Ensure the admin user exists and has password 1234.

    This is intended for test/demo builds requested by the client.
    """
    try:
        with Session() as s:
            from sqlalchemy import select as _select
            admin = s.execute(_select(User).where(User.username == "admin")).scalar_one_or_none()
            ph = hash_password("1234")
            if admin is None:
                s.add(User(username="admin", password_hash=ph, role="superadmin", permissions_json="", is_active=True))
                s.commit()
                return
            # Update password hash (do not change role/permissions)
            admin.password_hash = ph
            if admin.is_active is False:
                admin.is_active = True
            s.commit()
    except Exception:
        pass