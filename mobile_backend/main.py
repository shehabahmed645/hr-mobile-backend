from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Optional

from collections import defaultdict, deque
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from db import resolve_db_path, verify_password
from mobile_backend.config import settings


app = FastAPI(title=settings.app_name, docs_url="/docs" if settings.enable_docs else None, redoc_url="/redoc" if settings.enable_docs else None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts_list() or ["*"])
_RATE_BUCKETS = defaultdict(deque)


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else ""

def _rate_limit_ok(key: str, limit: int, window_seconds: int):
    now = datetime.utcnow().timestamp()
    bucket = _RATE_BUCKETS[key]
    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()
    if len(bucket) >= max(1, int(limit)):
        retry_after = max(1, int(window_seconds - (now - bucket[0])))
        return False, retry_after
    bucket.append(now)
    return True, 0

def _admin_key_ok(request: Request) -> bool:
    if not getattr(settings, "admin_api_key", ""):
        return True
    return request.headers.get("x-admin-api-key", "").strip() == settings.admin_api_key

@app.middleware("http")
async def security_middleware(request: Request, call_next):
    content_len = request.headers.get("content-length")
    if content_len and content_len.isdigit() and int(content_len) > int(settings.max_request_bytes):
        return JSONResponse({"detail": "Request too large"}, status_code=413)

    ip = _client_ip(request)
    path = request.url.path

    if path.startswith("/admin") and not _admin_key_ok(request):
        security_log("admin_blocked", "ip", ip, path, {"reason": "missing_or_invalid_admin_key"})
        return JSONResponse({"detail": "Admin API key required"}, status_code=401)

    ok, retry_after = _rate_limit_ok(
        key=f"all:{ip}",
        limit=int(settings.rate_limit_requests_per_window),
        window_seconds=int(settings.rate_limit_window_seconds),
    )
    if not ok:
        return JSONResponse({"detail": "Too many requests", "retry_after": retry_after}, status_code=429)

    if path == "/mobile/auth/login":
        ok, retry_after = _rate_limit_ok(
            key=f"login:{ip}",
            limit=max(3, int(settings.login_max_failures)),
            window_seconds=max(60, int(settings.login_lock_window_minutes) * 60),
        )
        if not ok:
            security_log("login_rate_limited", "ip", ip, path, {"retry_after": retry_after})
            return JSONResponse({"detail": "Too many login attempts", "retry_after": retry_after}, status_code=429)

    response = await call_next(request)
    if settings.secure_headers_enabled:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
    return response


DB_PATH = resolve_db_path("hr.db")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def ensure_schema() -> None:
    con = connect()
    try:
        cur = con.cursor()

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS mobile_api_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code TEXT NOT NULL,
                token TEXT NOT NULL UNIQUE,
                device_id TEXT,
                device_name TEXT,
                platform TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT,
                last_seen_at TEXT
            )
            '''
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_sessions_token ON mobile_api_sessions(token)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_sessions_code ON mobile_api_sessions(employee_code)")

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS mobile_security_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                actor_type TEXT,
                actor_value TEXT,
                ip_address TEXT,
                endpoint TEXT,
                details_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS employee_mobile_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                employee_code TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                mobile_enabled INTEGER NOT NULL DEFAULT 1,
                must_change_password INTEGER NOT NULL DEFAULT 1,
                last_login_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS employee_mobile_devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                employee_code TEXT NOT NULL,
                device_id TEXT NOT NULL UNIQUE,
                device_name TEXT,
                platform TEXT,
                app_version TEXT,
                fcm_token TEXT,
                token_status TEXT DEFAULT 'missing',
                last_active_at TEXT,
                is_enabled INTEGER NOT NULL DEFAULT 1,
                is_primary INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS notifications_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                target_type TEXT NOT NULL DEFAULT 'all',
                target_value TEXT,
                branch TEXT,
                employee_code TEXT,
                employee_name TEXT,
                delivery_state TEXT NOT NULL DEFAULT 'queued',
                read_state TEXT NOT NULL DEFAULT 'unread',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                sent_by TEXT,
                device_id TEXT,
                notes TEXT
            )
            '''
        )

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS mobile_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emp_code TEXT NOT NULL,
                emp_name TEXT,
                branch TEXT,
                request_type TEXT NOT NULL,
                details TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                manager_note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                approved_by TEXT,
                approved_at TEXT
            )
            '''
        )

        cur.execute(
            '''
            CREATE TABLE IF NOT EXISTS mobile_payslip_sync_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code TEXT NOT NULL,
                employee_name TEXT,
                month_key TEXT,
                payload_json TEXT,
                sync_state TEXT DEFAULT 'pending',
                queued_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_synced_at TEXT,
                last_error TEXT,
                published_by TEXT
            )
            '''
        )

        con.commit()
    finally:
        con.close()


def security_log(event_type: str, actor_type: str = "", actor_value: str = "", endpoint: str = "", details: Optional[dict[str, Any]] = None) -> None:
    con = connect()
    try:
        con.execute(
            "INSERT INTO mobile_security_events (event_type, actor_type, actor_value, endpoint, details_json) VALUES (?, ?, ?, ?, ?)",
            (event_type, actor_type, actor_value, endpoint, json.dumps(details or {}, ensure_ascii=False)),
        )
        con.commit()
    finally:
        con.close()


def employee_by_code(employee_code: str) -> Optional[sqlite3.Row]:
    con = connect()
    try:
        row = con.execute(
            "SELECT id, code, name, COALESCE(branch,'') AS branch, COALESCE(job_title,'') AS job_title FROM employees WHERE code=?",
            (employee_code,),
        ).fetchone()
        return row
    finally:
        con.close()


def get_account(employee_code: str) -> Optional[sqlite3.Row]:
    con = connect()
    try:
        row = con.execute(
            "SELECT * FROM employee_mobile_accounts WHERE employee_code=?",
            (employee_code,),
        ).fetchone()
        return row
    finally:
        con.close()


def get_or_create_device(employee_id: int, employee_code: str, device_id: str, device_name: str, platform: str, app_version: str) -> sqlite3.Row:
    con = connect()
    try:
        row = con.execute(
            "SELECT * FROM employee_mobile_devices WHERE device_id=?",
            (device_id,),
        ).fetchone()
        if row is None:
            con.execute(
                '''
                INSERT INTO employee_mobile_devices
                (employee_id, employee_code, device_id, device_name, platform, app_version, is_enabled, is_primary, last_active_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, 1, ?)
                ''',
                (employee_id, employee_code, device_id, device_name, platform, app_version, now_iso()),
            )
            con.commit()
            row = con.execute("SELECT * FROM employee_mobile_devices WHERE device_id=?", (device_id,)).fetchone()
        else:
            con.execute(
                "UPDATE employee_mobile_devices SET device_name=?, platform=?, app_version=?, last_active_at=?, updated_at=CURRENT_TIMESTAMP WHERE device_id=?",
                (device_name, platform, app_version, now_iso(), device_id),
            )
            con.commit()
            row = con.execute("SELECT * FROM employee_mobile_devices WHERE device_id=?", (device_id,)).fetchone()
        return row
    finally:
        con.close()


def create_session(employee_code: str, device_id: str, device_name: str, platform: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.utcnow() + timedelta(days=7)).isoformat(timespec="seconds")
    con = connect()
    try:
        con.execute(
            '''
            INSERT INTO mobile_api_sessions
            (employee_code, token, device_id, device_name, platform, is_active, expires_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            ''',
            (employee_code, token, device_id, device_name, platform, expires_at, now_iso()),
        )
        con.commit()
        return token
    finally:
        con.close()


def require_session(authorization: Optional[str]) -> sqlite3.Row:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    con = connect()
    try:
        row = con.execute(
            "SELECT * FROM mobile_api_sessions WHERE token=? AND is_active=1",
            (token,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Invalid session")
        return row
    finally:
        con.close()




def hash_password(password: str) -> str:
    # Uses the existing desktop hashing helper if available.
    from db import hash_password as _hash_password
    return _hash_password(password)

def update_user_password(employee_code: str, password_hash: str) -> None:
    con = connect()
    try:
        con.execute(
            "UPDATE employee_mobile_accounts SET password_hash=?, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
            (password_hash, employee_code),
        )
        con.commit()
    finally:
        con.close()

def set_must_change_password(employee_code: str, value: bool) -> None:
    con = connect()
    try:
        con.execute(
            "UPDATE employee_mobile_accounts SET must_change_password=?, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
            (1 if value else 0, employee_code),
        )
        con.commit()
    finally:
        con.close()

class LoginBody(BaseModel):
    employee_code: str
    password: str
    device_id: str
    device_name: str = "Mobile Device"
    platform: str = "android"
    app_version: str = "0.1.0"


class RequestBody(BaseModel):
    request_type: str
    payload_json: dict[str, Any]


class LogoutBody(BaseModel):
    logout_all: bool = False


@app.on_event("startup")
def _startup() -> None:
    ensure_schema()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "db_path": DB_PATH, "time": now_iso()}


@app.post("/mobile/auth/login")
def mobile_auth_login(body: LoginBody) -> dict[str, Any]:
    employee_code = body.employee_code.strip()
    emp = employee_by_code(employee_code)
    if emp is None:
        security_log("login_failed", "employee_code", employee_code, "/mobile/auth/login", {"reason": "employee_not_found"})
        raise HTTPException(status_code=404, detail="Employee not found")

    account = get_account(employee_code)
    if account is None:
        security_log("login_failed", "employee_code", employee_code, "/mobile/auth/login", {"reason": "mobile_account_not_found"})
        raise HTTPException(status_code=403, detail="Mobile account not found")

    if int(account["is_active"] or 0) != 1 or int(account["mobile_enabled"] or 0) != 1:
        security_log("login_failed", "employee_code", employee_code, "/mobile/auth/login", {"reason": "account_disabled"})
        raise HTTPException(status_code=403, detail="Mobile account is disabled")

    if not verify_password(body.password, account["password_hash"]):
        security_log("login_failed", "employee_code", employee_code, "/mobile/auth/login", {"reason": "invalid_password"})
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if bool(account["must_change_password"]):
        security_log("login_password_change_required", "employee_code", employee_code, "/mobile/auth/login", {"device_id": body.device_id})
        return {
            "ok": False,
            "must_change_password": True,
            "employee_code": employee_code,
            "detail": "Password change required",
        }

    device = get_or_create_device(
        employee_id=int(emp["id"]),
        employee_code=employee_code,
        device_id=body.device_id,
        device_name=body.device_name,
        platform=body.platform,
        app_version=body.app_version,
    )

    if int(device["is_enabled"] or 0) != 1:
        security_log("login_failed", "employee_code", employee_code, "/mobile/auth/login", {"reason": "device_disabled"})
        raise HTTPException(status_code=403, detail="Device is disabled")

    token = create_session(employee_code, body.device_id, body.device_name, body.platform)

    con = connect()
    try:
        con.execute(
            "UPDATE employee_mobile_accounts SET last_login_at=?, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
            (now_iso(), employee_code),
        )
        con.commit()
    finally:
        con.close()

    security_log("login_success", "employee_code", employee_code, "/mobile/auth/login", {"device_id": body.device_id})
    return {
        "ok": True,
        "token": token,
        "employee_code": employee_code,
        "must_change_password": False,
    }




class ChangePasswordBody(BaseModel):
    employee_code: str
    current_password: str
    new_password: str


@app.post("/mobile/auth/change-password")
def mobile_auth_change_password(body: ChangePasswordBody) -> dict[str, Any]:
    employee_code = body.employee_code.strip()
    account = get_account(employee_code)
    if account is None:
        raise HTTPException(status_code=404, detail="Mobile account not found")

    if not verify_password(body.current_password, account["password_hash"]):
        security_log("change_password_failed", "employee_code", employee_code, "/mobile/auth/change-password", {"reason": "invalid_current_password"})
        raise HTTPException(status_code=401, detail="Invalid current password")

    if not body.new_password or len(body.new_password.strip()) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters")

    new_hash = hash_password(body.new_password.strip())
    update_user_password(employee_code, new_hash)
    set_must_change_password(employee_code, False)

    security_log("change_password_success", "employee_code", employee_code, "/mobile/auth/change-password", {})
    return {
        "ok": True,
        "detail": "Password updated successfully",
        "employee_code": employee_code,
        "must_change_password": False,
    }

@app.post("/mobile/auth/logout")
def mobile_auth_logout(body: LogoutBody, authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    con = connect()
    try:
        if body.logout_all:
            con.execute("UPDATE mobile_api_sessions SET is_active=0 WHERE employee_code=?", (session["employee_code"],))
        else:
            con.execute("UPDATE mobile_api_sessions SET is_active=0 WHERE id=?", (session["id"],))
        affected = con.total_changes
        con.commit()
    finally:
        con.close()
    security_log("logout", "employee_code", session["employee_code"], "/mobile/auth/logout", {"logout_all": body.logout_all})
    return {"ok": True, "affected": affected}


@app.get("/mobile/me")
def mobile_me(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    emp = employee_by_code(session["employee_code"])
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return {
        "ok": True,
        "employee_code": emp["code"],
        "name": emp["name"],
        "branch": emp["branch"],
        "job_title": emp["job_title"],
        "device_id": session["device_id"],
        "device_name": session["device_name"],
        "platform": session["platform"],
    }


@app.get("/mobile/notifications")
def mobile_notifications(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    emp = employee_by_code(session["employee_code"])
    branch = str(emp["branch"] if emp else "")
    con = connect()
    try:
        rows = con.execute(
            '''
            SELECT id, title, message, created_at, read_state, delivery_state
            FROM notifications_queue
            WHERE target_type='all'
               OR employee_code=?
               OR branch=?
            ORDER BY id DESC
            LIMIT 100
            ''',
            (session["employee_code"], branch),
        ).fetchall()
        return {"ok": True, "items": [dict(r) for r in rows]}
    finally:
        con.close()


@app.get("/mobile/requests")
def mobile_requests_get(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    con = connect()
    try:
        rows = con.execute(
            '''
            SELECT id, request_type, details, status, manager_note AS review_note, created_at
            FROM mobile_requests
            WHERE emp_code=?
            ORDER BY id DESC
            LIMIT 100
            ''',
            (session["employee_code"],),
        ).fetchall()
        return {"ok": True, "items": [dict(r) for r in rows]}
    finally:
        con.close()


@app.post("/mobile/requests")
def mobile_requests_post(body: RequestBody, authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    emp = employee_by_code(session["employee_code"])
    con = connect()
    try:
        con.execute(
            '''
            INSERT INTO mobile_requests
            (emp_code, emp_name, branch, request_type, details, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
            ''',
            (
                session["employee_code"],
                str(emp["name"] if emp else ""),
                str(emp["branch"] if emp else ""),
                body.request_type,
                json.dumps(body.payload_json, ensure_ascii=False),
            ),
        )
        req_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit()
        return {"ok": True, "request_id": req_id}
    finally:
        con.close()


@app.get("/mobile/statement")
def mobile_statement(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    session = require_session(authorization)
    con = connect()
    try:
        row = con.execute(
            '''
            SELECT employee_code, employee_name, month_key, payload_json, sync_state, queued_at
            FROM mobile_payslip_sync_queue
            WHERE employee_code=?
            ORDER BY id DESC
            LIMIT 1
            ''',
            (session["employee_code"],),
        ).fetchone()
        if row and row["payload_json"]:
            try:
                payload = json.loads(row["payload_json"])
                if isinstance(payload, dict):
                    payload.setdefault("employee_code", session["employee_code"])
                    return {"ok": True, **payload}
            except Exception:
                pass

        emp = employee_by_code(session["employee_code"])
        return {
            "ok": True,
            "summary": {
                "employee_code": session["employee_code"],
                "employee_name": str(emp["name"] if emp else ""),
                "note": "لا يوجد payslip منشور بعد من الديسكتوب",
            },
            "items": [],
        }
    finally:
        con.close()


@app.get("/admin/mobile/config")
def admin_mobile_config() -> dict[str, Any]:
    return {"ok": True, "db_path": DB_PATH}


@app.get("/admin/mobile/system/status")
def admin_system_status() -> dict[str, Any]:
    con = connect()
    try:
        sessions = con.execute("SELECT COUNT(*) AS cnt FROM mobile_api_sessions WHERE is_active=1").fetchone()["cnt"]
        reqs = con.execute("SELECT COUNT(*) AS cnt FROM mobile_requests").fetchone()["cnt"]
        notes = con.execute("SELECT COUNT(*) AS cnt FROM notifications_queue").fetchone()["cnt"]
        return {
            "ok": True,
            "status": {
                "active_sessions": sessions,
                "mobile_requests": reqs,
                "notifications": notes,
            },
        }
    finally:
        con.close()


@app.get("/admin/mobile/security/summary")
def admin_security_summary(request: Request) -> dict[str, Any]:
    if not _admin_key_ok(request):
        raise HTTPException(status_code=401, detail="Admin API key required")
    con = connect()
    try:
        rows = con.execute(
            "SELECT event_type, COUNT(*) AS cnt FROM mobile_security_events GROUP BY event_type ORDER BY cnt DESC, event_type ASC LIMIT 50"
        ).fetchall()
        return {"ok": True, "items": [dict(r) for r in rows]}
    finally:
        con.close()
