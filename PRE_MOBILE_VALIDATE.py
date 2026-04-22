import os
import sqlite3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "hr.db"

REQUIRED_TABLES = [
    "mobile_api_sessions",
    "mobile_security_events",
    "employee_mobile_devices",
]

OPTIONAL_TABLES = [
    "attendance_mobile_sync_queue",
    "mobile_request_sync_queue",
    "mobile_payslip_sync_queue",
    "notifications_queue",
    "attendance_mobile_review_audit",
    "mobile_request_review_audit",
]

def check_db():
    result = {
        "db_exists": DB.exists(),
        "required_tables": {},
        "optional_tables": {},
        "ok": True,
    }
    if not DB.exists():
        result["ok"] = False
        return result
    con = sqlite3.connect(str(DB))
    try:
        cur = con.cursor()
        for t in REQUIRED_TABLES:
            row = cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
            exists = row is not None
            result["required_tables"][t] = exists
            if not exists:
                result["ok"] = False
        for t in OPTIONAL_TABLES:
            row = cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
            result["optional_tables"][t] = row is not None
        return result
    finally:
        con.close()

if __name__ == "__main__":
    report = check_db()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)
