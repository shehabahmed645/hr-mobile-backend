
from __future__ import annotations

import json
import os
import random
import sqlite3
import socket
import string
import webbrowser
from datetime import datetime, timedelta
from dataclasses import dataclass
from pathlib import Path

import requests
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPushButton,
    QLabel, QTabWidget, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QComboBox, QFrame, QAbstractItemView, QTextEdit, QMenu, QDateEdit, QTextBrowser, QDialog, QCheckBox, QApplication
)

from db import resolve_db_path, hash_password


CONFIG_PATH = Path(__file__).resolve().with_name("mobile_settings.json")


_LIGHT_POPUP_QSS = """
QAbstractItemView {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cfd8e3;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
}
QAbstractItemView::item {
    background-color: #ffffff;
    color: #0f172a;
    min-height: 24px;
    padding: 4px 8px;
}
QAbstractItemView::item:selected {
    background-color: #dbeafe;
    color: #0f172a;
}
QMenu {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cfd8e3;
}
QMenu::item:selected {
    background-color: #dbeafe;
    color: #0f172a;
}
"""


def _safe_hostname():
    try:
        return socket.gethostname()
    except Exception:
        return "unknown_device"


def _apply_light_popup_style(widget):
    try:
        if widget is None:
            return
        base_ss = widget.styleSheet() or ''
        if _LIGHT_POPUP_QSS not in base_ss:
            widget.setStyleSheet((base_ss + '\\n' + _LIGHT_POPUP_QSS).strip())
    except Exception:
        pass


def _fix_combo_popup_once(combo):
    try:
        if combo is None:
            return
        _apply_light_popup_style(combo)
        view = combo.view() if hasattr(combo, 'view') else None
        if view is not None:
            _apply_light_popup_style(view)
            try:
                _apply_light_popup_style(view.window())
            except Exception:
                pass
        if not getattr(combo, '_oai_local_popup_wrapped', False):
            try:
                _orig_show = combo.showPopup

                def _wrapped(_orig=_orig_show, _combo=combo):
                    _apply_light_popup_style(_combo)
                    try:
                        _view = _combo.view() if hasattr(_combo, 'view') else None
                        if _view is not None:
                            _apply_light_popup_style(_view)
                            _apply_light_popup_style(_view.window())
                    except Exception:
                        pass
                    return _orig()

                combo.showPopup = _wrapped
                combo._oai_local_popup_wrapped = True
            except Exception:
                pass
    except Exception:
        pass




def _status_visuals(status: str):
    normalized = str(status or '').strip()
    mapping = {
        'Approved': {
            'label': '✓ معتمد', 'bg': '#dcfce7', 'fg': '#166534', 'border': '#86efac'
        },
        'Auto-Approved': {
            'label': '⚡ اعتماد تلقائي', 'bg': '#dbeafe', 'fg': '#1d4ed8', 'border': '#93c5fd'
        },
        'Rejected': {
            'label': '✕ مرفوض', 'bg': '#fee2e2', 'fg': '#b91c1c', 'border': '#fca5a5'
        },
        'Suspicious': {
            'label': '⚠ مشتبه', 'bg': '#ffedd5', 'fg': '#c2410c', 'border': '#fdba74'
        },
        'Pending': {
            'label': '… معلق', 'bg': '#fef3c7', 'fg': '#92400e', 'border': '#fcd34d'
        },
    }
    return mapping.get(normalized, {'label': normalized or '-', 'bg': '#f8fafc', 'fg': '#334155', 'border': '#cbd5e1'})


def _sync_visuals(sync_state: str):
    normalized = str(sync_state or '').strip()
    mapping = {
        'pending': {'label': '⟳ معلقة', 'bg': '#fff7ed', 'fg': '#9a3412', 'border': '#fdba74'},
        'synced': {'label': '✓ متزامنة', 'bg': '#ecfdf5', 'fg': '#166534', 'border': '#86efac'},
        'failed': {'label': '✕ فشلت', 'bg': '#fef2f2', 'fg': '#b91c1c', 'border': '#fca5a5'},
    }
    return mapping.get(normalized, {'label': normalized or '-', 'bg': '#f8fafc', 'fg': '#334155', 'border': '#cbd5e1'})


def _style_status_item(item: QTableWidgetItem, visuals: dict):
    try:
        item.setBackground(QColor(visuals['bg']))
        item.setForeground(QColor(visuals['fg']))
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        item.setTextAlignment(Qt.AlignCenter)
        item.setText(f"  {item.text()}  ")
    except Exception:
        pass


def _make_status_badge(text: str, visuals: dict, parent=None):
    lbl = QLabel(text, parent)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setStyleSheet(
        f"background:{visuals['bg']};color:{visuals['fg']};border:1px solid {visuals['border']};"
        "border-radius:10px;padding:4px 8px;font-weight:800;"
    )
    return lbl


def _apply_row_status_accent(table: QTableWidget, row: int, status: str):
    try:
        status_bg = {
            'Approved': '#f0fdf4',
            'Auto-Approved': '#eff6ff',
            'Rejected': '#fef2f2',
            'Suspicious': '#fff7ed',
            'Pending': '#fffbeb',
        }.get(str(status or '').strip(), '#ffffff')
        shade = QColor(status_bg)
        for col in range(table.columnCount()):
            if col in (9, 10):
                continue
            item = table.item(row, col)
            if item is None:
                continue
            item.setBackground(shade)
    except Exception:
        pass

def apply_local_popup_fix(root):
    try:
        if root is None or getattr(root, '_oai_local_popup_fix_done', False):
            return
        for combo in root.findChildren(QComboBox):
            _fix_combo_popup_once(combo)
        for view in root.findChildren(QAbstractItemView):
            _apply_light_popup_style(view)
        for menu in root.findChildren(QMenu):
            _apply_light_popup_style(menu)
        for de in root.findChildren(QDateEdit):
            _fix_combo_popup_once(de)
        root._oai_local_popup_fix_done = True
    except Exception:
        pass


class LazyMobileTab(QWidget):
    def __init__(self, factory, parent: QWidget | None = None):
        super().__init__(parent)
        self._factory = factory
        self._loaded = False
        self._inner = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def ensure_loaded(self):
        if self._loaded:
            if self._inner is not None:
                apply_local_popup_fix(self._inner)
            return self._inner
        widget = self._factory()
        self._inner = widget
        self._layout.addWidget(widget)
        self._loaded = True
        apply_local_popup_fix(widget)
        return widget


@dataclass
class MobileSettings:
    base_url: str = "http://127.0.0.1:8000"
    timeout: int = 5
    admin_token: str = ""


class MobileSettingsStore:
    @staticmethod
    def load() -> MobileSettings:
        try:
            if CONFIG_PATH.exists():
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                return MobileSettings(
                    base_url=str(data.get("base_url") or "http://127.0.0.1:8000").strip(),
                    timeout=int(data.get("timeout") or 5),
                    admin_token=str(data.get("admin_token") or "").strip(),
                )
        except Exception:
            pass
        return MobileSettings()

    @staticmethod
    def save(settings: MobileSettings) -> None:
        data = {
            "base_url": settings.base_url,
            "timeout": settings.timeout,
            "admin_token": settings.admin_token,
        }
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class MobileAdminApiClient:
    def __init__(self, settings: MobileSettings | None = None) -> None:
        self.settings = settings or MobileSettingsStore.load()

    def _base(self) -> str:
        return (self.settings.base_url or "").rstrip('/')

    def _headers(self) -> dict:
        headers = {'Accept': 'application/json'}
        token = str(self.settings.admin_token or '').strip()
        if token:
            headers['Authorization'] = f'Bearer {token}'
        return headers

    def _request(self, method: str, path: str, *, json_data=None, params=None) -> dict:
        url = f"{self._base()}/{path.lstrip('/')}"
        try:
            resp = requests.request(
                method.upper(),
                url,
                headers=self._headers(),
                json=json_data,
                params=params,
                timeout=max(1, int(self.settings.timeout or 5)),
                verify=bool(self.settings.verify_ssl),
            )
            payload = None
            try:
                payload = resp.json()
            except Exception:
                payload = {'text': (resp.text or '')[:4000]}
            return {
                'ok': 200 <= resp.status_code < 300,
                'status_code': resp.status_code,
                'payload': payload,
                'url': url,
            }
        except Exception as exc:
            return {
                'ok': False,
                'status_code': None,
                'payload': None,
                'error': f'{type(exc).__name__}: {exc}',
                'url': url,
            }

    def health_check(self) -> dict:
        return self._request('GET', '/health')

    def get_pending_requests(self) -> dict:
        return self._request('GET', '/admin/mobile/requests/pending')

    def get_devices(self) -> dict:
        return self._request('GET', '/admin/mobile/devices')

    def get_sync_status(self) -> dict:
        return self._request('GET', '/admin/mobile/sync/status')

    def approve_request(self, request_id: str, note: str = '') -> dict:
        return self._request('POST', f'/admin/mobile/requests/{request_id}/approve', json_data={'note': note})

    def reject_request(self, request_id: str, note: str = '') -> dict:
        return self._request('POST', f'/admin/mobile/requests/{request_id}/reject', json_data={'note': note})

    def get_statement_preview(self, employee_code: str, date_from: str = '', date_to: str = '') -> dict:
        params = {'employee_code': employee_code}
        if date_from:
            params['date_from'] = date_from
        if date_to:
            params['date_to'] = date_to
        return self._request('GET', '/admin/mobile/statement/preview', params=params)

    def send_test_broadcast(self, message: str, branch: str = '') -> dict:
        payload = {'message': message}
        if branch and branch != 'الكل':
            payload['branch'] = branch
        return self._request('POST', '/admin/mobile/notifications/broadcast', json_data=payload)


class MobileApiFoundationTab(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        note = QLabel('لوحة تأسيس Admin API للموبايل: اختبار الصحة، الطلبات، الأجهزة، المزامنة، المعاينة، والإرسال التجريبي من مكان واحد.')
        note.setWordWrap(True)
        note.setStyleSheet('color:#475569;font-weight:700;')

        top = QFrame(); top.setProperty('card', True)
        tl = QVBoxLayout(top); tl.setContentsMargins(12,12,12,12); tl.setSpacing(8)

        row1 = QHBoxLayout(); row1.setContentsMargins(0,0,0,0); row1.setSpacing(8)
        self.employee_code = QLineEdit(); self.employee_code.setPlaceholderText('كود الموظف لمعاينة كشف الحساب')
        self.request_id = QLineEdit(); self.request_id.setPlaceholderText('Request ID للاعتماد/الرفض')
        self.branch = QLineEdit(); self.branch.setPlaceholderText('فرع اختياري للإرسال')
        row1.addWidget(self.employee_code, 1)
        row1.addWidget(self.request_id, 1)
        row1.addWidget(self.branch, 1)

        row2 = QHBoxLayout(); row2.setContentsMargins(0,0,0,0); row2.setSpacing(8)
        self.message = QLineEdit(); self.message.setPlaceholderText('رسالة اختبار Broadcast')
        self.note = QLineEdit(); self.note.setPlaceholderText('ملاحظة اعتماد/رفض')
        row2.addWidget(self.message, 2)
        row2.addWidget(self.note, 1)

        actions = QHBoxLayout(); actions.setContentsMargins(0,0,0,0); actions.setSpacing(8)
        self.btn_health = QPushButton('Health Check')
        self.btn_requests = QPushButton('الطلبات المعلقة')
        self.btn_devices = QPushButton('الأجهزة')
        self.btn_sync = QPushButton('Sync Monitor')
        self.btn_statement = QPushButton('معاينة كشف حساب')
        self.btn_broadcast = QPushButton('Broadcast تجريبي')
        self.btn_approve = QPushButton('اعتماد طلب')
        self.btn_reject = QPushButton('رفض طلب')
        for b in [self.btn_health,self.btn_requests,self.btn_devices,self.btn_sync,self.btn_statement,self.btn_broadcast,self.btn_approve,self.btn_reject]:
            actions.addWidget(b)
        actions.addStretch(1)

        tl.addLayout(row1)
        tl.addLayout(row2)
        tl.addLayout(actions)

        kpis = QFrame(); kpis.setProperty('card', True)
        kl = QHBoxLayout(kpis); kl.setContentsMargins(12,10,12,10); kl.setSpacing(8)
        self.kpi_base = QLabel('Base URL: -')
        self.kpi_auth = QLabel('Auth: بدون Token')
        self.kpi_last = QLabel('آخر اختبار: -')
        self.kpi_status = QLabel('الحالة: غير مختبرة')
        for w in [self.kpi_base, self.kpi_auth, self.kpi_last, self.kpi_status]:
            w.setStyleSheet('font-weight:900;color:#0f172a;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px 12px;')
            kl.addWidget(w)
        kl.addStretch(1)

        self.table = QTableWidget(0, 5)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalHeaderLabels(['الاختبار','النتيجة','HTTP','المسار','الوقت'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        self.preview = QTextEdit(); self.preview.setReadOnly(True); self.preview.setPlaceholderText('تفاصيل آخر استجابة ستظهر هنا')
        self.preview.setMinimumHeight(180)

        root.addWidget(note)
        root.addWidget(top)
        root.addWidget(kpis)
        root.addWidget(self.table, 1)
        root.addWidget(self.preview)

        for btn, handler in [
            (self.btn_health, self.run_health),
            (self.btn_requests, self.run_requests),
            (self.btn_devices, self.run_devices),
            (self.btn_sync, self.run_sync),
            (self.btn_statement, self.run_statement),
            (self.btn_broadcast, self.run_broadcast),
            (self.btn_approve, self.run_approve),
            (self.btn_reject, self.run_reject),
        ]:
            btn.clicked.connect(handler)

        self.refresh_kpis()

    def _client(self) -> MobileAdminApiClient:
        return MobileAdminApiClient(MobileSettingsStore.load())

    def refresh_kpis(self, result: dict | None = None):
        s = MobileSettingsStore.load()
        self.kpi_base.setText(f'Base URL: {s.base_url or "-"}')
        self.kpi_auth.setText('Auth: Token موجود' if str(s.admin_token or '').strip() else 'Auth: بدون Token')
        if result is None:
            return
        self.kpi_last.setText('آخر اختبار: ' + datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        self.kpi_status.setText('الحالة: ناجح ✅' if result.get('ok') else 'الحالة: فشل ❌')

    def _append_result(self, title: str, result: dict):
        row = self.table.rowCount()
        self.table.insertRow(row)
        ok = bool(result.get('ok'))
        vals = [title, 'نجاح' if ok else 'فشل', str(result.get('status_code') or '-'), result.get('url') or '-', datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
        for c, v in enumerate(vals):
            item = QTableWidgetItem(str(v))
            if c == 1:
                visuals = {'bg': '#dcfce7', 'fg': '#166534', 'border': '#86efac'} if ok else {'bg': '#fee2e2', 'fg': '#b91c1c', 'border': '#fca5a5'}
                _style_status_item(item, {'label':str(v), **visuals})
            self.table.setItem(row, c, item)
        pretty = json.dumps(result.get('payload'), ensure_ascii=False, indent=2) if result.get('payload') is not None else (result.get('error') or '')
        self.preview.setPlainText(pretty[:12000])
        self.refresh_kpis(result)

    def run_health(self):
        self._append_result('Health Check', self._client().health_check())

    def run_requests(self):
        self._append_result('Pending Requests', self._client().get_pending_requests())

    def run_devices(self):
        self._append_result('Devices', self._client().get_devices())

    def run_sync(self):
        self._append_result('Sync Monitor', self._client().get_sync_status())

    def run_statement(self):
        code = self.employee_code.text().strip()
        if not code:
            QMessageBox.warning(self, 'Admin API', 'أدخل كود الموظف أولًا')
            return
        self._append_result('Statement Preview', self._client().get_statement_preview(code))

    def run_broadcast(self):
        msg = self.message.text().strip()
        if not msg:
            QMessageBox.warning(self, 'Admin API', 'اكتب رسالة الاختبار أولًا')
            return
        self._append_result('Test Broadcast', self._client().send_test_broadcast(msg, self.branch.text().strip()))

    def run_approve(self):
        req = self.request_id.text().strip()
        if not req:
            QMessageBox.warning(self, 'Admin API', 'أدخل Request ID أولًا')
            return
        self._append_result('Approve Request', self._client().approve_request(req, self.note.text().strip()))

    def run_reject(self):
        req = self.request_id.text().strip()
        if not req:
            QMessageBox.warning(self, 'Admin API', 'أدخل Request ID أولًا')
            return
        self._append_result('Reject Request', self._client().reject_request(req, self.note.text().strip()))

class MobileAccountService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")
        self._ensure_table()

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _ensure_table(self) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute(
                """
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
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_accounts_emp_id ON employee_mobile_accounts(employee_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_accounts_code ON employee_mobile_accounts(employee_code)")
            con.commit()
        finally:
            con.close()

    def list_branches(self) -> list[str]:
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(branch,'') AS branch FROM employees ORDER BY branch").fetchall()
            return [str(r[0]) for r in rows if str(r[0]).strip()]
        finally:
            con.close()

    def list_accounts(self, *, search: str = "", branch: str = "", enabled_filter: str = "الكل") -> list[sqlite3.Row]:
        con = self._connect()
        try:
            sql = """
            SELECT
                e.id AS employee_id,
                e.code AS employee_code,
                e.name AS employee_name,
                COALESCE(e.branch,'') AS branch,
                COALESCE(e.job_title,'') AS job_title,
                COALESCE(e.is_active,1) AS employee_active,
                a.id AS account_id,
                COALESCE(a.mobile_enabled,0) AS mobile_enabled,
                COALESCE(a.is_active,0) AS account_active,
                COALESCE(a.must_change_password,0) AS must_change_password,
                COALESCE(a.last_login_at,'') AS last_login_at
            FROM employees e
            LEFT JOIN employee_mobile_accounts a ON a.employee_id = e.id
            WHERE 1=1
            """
            params = []
            if search.strip():
                sql += " AND (e.code LIKE ? OR e.name LIKE ?)"
                q = f"%{search.strip()}%"
                params.extend([q, q])
            if branch.strip() and branch != "الكل":
                sql += " AND COALESCE(e.branch,'') = ?"
                params.append(branch.strip())
            if enabled_filter == "مفعل فقط":
                sql += " AND COALESCE(a.mobile_enabled,0) = 1"
            elif enabled_filter == "غير مفعل فقط":
                sql += " AND COALESCE(a.mobile_enabled,0) = 0"
            sql += " ORDER BY e.code"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    @staticmethod
    def _generate_password(length: int = 8) -> str:
        # Exclude ambiguous characters: O, 0, I, l, 1
        chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
        return "".join(random.choice(chars) for _ in range(length))

    def create_account(self, employee_id: int, employee_code: str, password: str | None = None) -> str:
        password = password or self._generate_password()
        con = self._connect()
        try:
            cur = con.cursor()
            existing = cur.execute(
                "SELECT id FROM employee_mobile_accounts WHERE employee_id=? OR employee_code=?",
                (employee_id, employee_code),
            ).fetchone()
            if existing:
                raise ValueError("الحساب موجود بالفعل لهذا الموظف")
            cur.execute(
                """
                INSERT INTO employee_mobile_accounts (
                    employee_id, employee_code, password_hash, is_active,
                    mobile_enabled, must_change_password
                ) VALUES (?, ?, ?, 1, 1, 1)
                """,
                (employee_id, employee_code, hash_password(password)),
            )
            con.commit()
            return password
        finally:
            con.close()

    def set_enabled(self, employee_code: str, enabled: bool) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute(
                "UPDATE employee_mobile_accounts SET mobile_enabled=?, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
                (1 if enabled else 0, employee_code),
            )
            con.commit()
        finally:
            con.close()

    def force_password_change(self, employee_code: str, force: bool = True) -> None:
        con = self._connect()
        try:
            con.execute(
                "UPDATE employee_mobile_accounts SET must_change_password=?, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
                (1 if force else 0, employee_code),
            )
            con.commit()
        finally:
            con.close()

    def reset_password(self, employee_code: str, password: str | None = None) -> str:
        password = password or self._generate_password()
        con = self._connect()
        try:
            con.execute(
                "UPDATE employee_mobile_accounts SET password_hash=?, must_change_password=1, updated_at=CURRENT_TIMESTAMP WHERE employee_code=?",
                (hash_password(password), employee_code),
            )
            con.commit()
            return password
        finally:
            con.close()




class MobileRequestService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")
        self._ensure_table()

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _ensure_table(self) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute(
                """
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
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_requests_status ON mobile_requests(status)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_requests_emp_code ON mobile_requests(emp_code)")
            con.commit()
        finally:
            con.close()

    def seed_demo_if_empty(self) -> None:
        con = self._connect()
        try:
            cnt = con.execute("SELECT COUNT(*) FROM mobile_requests").fetchone()[0]
            if cnt:
                return
            rows = con.execute(
                "SELECT code,name,COALESCE(branch,'') FROM employees ORDER BY code LIMIT 5"
            ).fetchall()
            samples = [
                ("leave", "طلب إجازة يوم واحد"),
                ("advance", "طلب سلفة بمبلغ 1500"),
                ("permission", "طلب إذن ساعتين"),
                ("attendance_adjustment", "طلب تعديل حضور"),
                ("profile_update", "طلب تحديث بيانات الهاتف"),
            ]
            for idx, r in enumerate(rows):
                t, d = samples[idx % len(samples)]
                con.execute(
                    "INSERT INTO mobile_requests (emp_code, emp_name, branch, request_type, details, status) VALUES (?, ?, ?, ?, ?, 'pending')",
                    (r[0], r[1], r[2], t, d),
                )
            con.commit()
        finally:
            con.close()

    def list_requests(self, *, search: str = "", branch: str = "", status_filter: str = "الكل", type_filter: str = "الكل"):
        con = self._connect()
        try:
            sql = "SELECT * FROM mobile_requests WHERE 1=1"
            params = []
            if search.strip():
                q = f"%{search.strip()}%"
                sql += " AND (emp_code LIKE ? OR COALESCE(emp_name,'') LIKE ? OR COALESCE(details,'') LIKE ?)"
                params.extend([q, q, q])
            if branch.strip() and branch != "الكل":
                sql += " AND COALESCE(branch,'') = ?"
                params.append(branch.strip())
            if status_filter != "الكل":
                status_map = {"معلق": "pending", "مقبول": "approved", "مرفوض": "rejected"}
                sql += " AND status = ?"
                params.append(status_map.get(status_filter, status_filter))
            if type_filter != "الكل":
                type_map = {"إجازة": "leave", "سلفة": "advance", "إذن": "permission", "تعديل حضور": "attendance_adjustment", "تحديث بيانات": "profile_update"}
                sql += " AND request_type = ?"
                params.append(type_map.get(type_filter, type_filter))
            sql += " ORDER BY id DESC LIMIT 300"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def set_status(self, req_id: int, status: str, approved_by: str = "", manager_note: str = "") -> None:
        con = self._connect()
        try:
            con.execute(
                "UPDATE mobile_requests SET status=?, approved_by=?, manager_note=?, approved_at=? WHERE id=?",
                (status, approved_by, manager_note, datetime.now().isoformat(timespec='seconds'), req_id),
            )
            con.commit()
        finally:
            con.close()


class MobileRequestsTab(QWidget):
    TYPE_LABELS = {
        "leave": "إجازة",
        "advance": "سلفة",
        "permission": "إذن",
        "attendance_adjustment": "تعديل حضور",
        "profile_update": "تحديث بيانات",
    }
    STATUS_LABELS = {
        "pending": "معلق",
        "approved": "مقبول",
        "rejected": "مرفوض",
    }

    def __init__(self, current_user=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.current_user = current_user
        self.svc = MobileRequestService()
        self.svc.seed_demo_if_empty()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame()
        filters.setProperty("card", True)
        fl = QHBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث بالكود أو الاسم أو التفاصيل")
        self.branch = QComboBox()
        self.branch.addItem("الكل")
        for b in MobileAccountService().list_branches():
            self.branch.addItem(b)
        self.status_filter = QComboBox()
        self.status_filter.addItems(["الكل", "معلق", "مقبول", "مرفوض"])
        self.type_filter = QComboBox()
        self.type_filter.addItems(["الكل", "إجازة", "سلفة", "إذن", "تعديل حضور", "تحديث بيانات"])
        self.btn_refresh = QPushButton("تحديث")
        self.btn_approve = QPushButton("موافقة")
        self.btn_reject = QPushButton("رفض")

        fl.addWidget(self.search, 2)
        fl.addWidget(self.branch, 1)
        fl.addWidget(self.status_filter, 1)
        fl.addWidget(self.type_filter, 1)
        fl.addWidget(self.btn_refresh)
        fl.addWidget(self.btn_approve)
        fl.addWidget(self.btn_reject)

        self.table = QTableWidget(0, 8)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setHorizontalHeaderLabels([
            "رقم", "الكود", "الاسم", "الفرع", "النوع", "التفاصيل", "الحالة", "التاريخ"
        ])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)

        note_row = QHBoxLayout()
        self.status_lbl = QLabel("جاهز")
        self.status_lbl.setStyleSheet("color:#64748b;font-weight:700;")
        note_row.addWidget(self.status_lbl)
        note_row.addStretch(1)

        root.addWidget(filters)
        root.addLayout(note_row)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.search.returnPressed.connect(self.load_data)
        self.branch.currentIndexChanged.connect(self.load_data)
        self.status_filter.currentIndexChanged.connect(self.load_data)
        self.type_filter.currentIndexChanged.connect(self.load_data)
        self.btn_approve.clicked.connect(lambda: self.set_selected_status("approved"))
        self.btn_reject.clicked.connect(lambda: self.set_selected_status("rejected"))

        self.load_data()
        apply_local_popup_fix(self)

    def _current_row_data(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _selected_row_ids(self) -> list[int]:
        ids: list[int] = []
        seen: set[int] = set()
        for item in self.table.selectedItems():
            row = item.row()
            row_item = self.table.item(row, 0)
            if not row_item:
                continue
            data = row_item.data(Qt.UserRole) or {}
            try:
                row_id = int(data.get('id'))
            except Exception:
                continue
            if row_id not in seen:
                seen.add(row_id)
                ids.append(row_id)
        return ids

    def _selected_rows_data(self) -> list[dict]:
        rows: list[dict] = []
        seen: set[int] = set()
        for item in self.table.selectedItems():
            row = item.row()
            row_item = self.table.item(row, 0)
            if not row_item:
                continue
            data = dict(row_item.data(Qt.UserRole) or {})
            try:
                row_id = int(data.get('id'))
            except Exception:
                continue
            if row_id not in seen:
                seen.add(row_id)
                rows.append(data)
        if not rows:
            current = self._current_row_data()
            if current:
                rows.append(dict(current))
        return rows

    def on_selection_changed(self):
        self.refresh_details()
        self.update_selection_kpi()
        self._refresh_map_hint()

    def update_selection_kpi(self):
        self.kpi_selected.setText(f"المحدد: {len(self._selected_rows_data())}")

    def _parse_selected_coordinates(self):
        data = self._current_row_data()
        if not data:
            return None, None, None
        try:
            lat = float(data.get('latitude'))
            lng = float(data.get('longitude'))
            return lat, lng, data
        except Exception:
            return None, None, data

    def _map_url(self, lat: float, lng: float) -> str:
        return f"https://www.google.com/maps?q={lat},{lng}&z=16"

    def _set_map_html_fallback(self, lat: float | None, lng: float | None, status_text: str = ''):
        if lat is None or lng is None:
            self.map_view.setHtml('<div style="font-weight:700;color:#64748b;">لا توجد إحداثيات صالحة لهذا السجل.</div>')
            return
        url = self._map_url(lat, lng)
        self.map_view.setHtml(
            f"""
            <div style='font-family:Segoe UI,Tahoma; color:#0f172a;'>
              <div style='font-size:16px;font-weight:800;margin-bottom:8px;'>معاينة الموقع المحدد</div>
              <div style='margin-bottom:6px;'>Lat: <b>{lat:.6f}</b> | Lng: <b>{lng:.6f}</b></div>
              <div style='margin-bottom:10px;'>الحالة الحالية: <b>{status_text or '-'}</b></div>
              <div style='padding:14px;border:1px dashed #cbd5e1;border-radius:10px;background:#ffffff;'>
                لم يتم تحميل عنصر خريطة داخلي في هذه البيئة.
                <a href='{url}'>اضغط هنا لفتح الموقع في Google Maps</a>
              </div>
            </div>
            """
        )

    def show_selected_map_preview(self):
        lat, lng, data = self._parse_selected_coordinates()
        status_text = self.STATUS_LABELS.get((data or {}).get('status'), (data or {}).get('status') or '') if data else ''
        if lat is None or lng is None:
            QMessageBox.information(self, 'معاينة الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة لعرضها على الخريطة')
            self._set_map_html_fallback(None, None, status_text)
            return
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            if self._map_web_view is None:
                self._map_web_view = QWebEngineView(self.map_card)
                self._map_web_view.setMinimumHeight(220)
                self.map_card.layout().replaceWidget(self.map_view, self._map_web_view)
                self.map_view.hide()
            self._map_web_view.show()
            self._map_web_view.setUrl(self._map_url(lat, lng))
        except Exception:
            self._set_map_html_fallback(lat, lng, status_text)
            self.map_view.show()
            if self._map_web_view is not None:
                self._map_web_view.hide()

    def open_selected_map_in_browser(self):
        lat, lng, data = self._parse_selected_coordinates()
        if lat is None or lng is None:
            QMessageBox.information(self, 'فتح الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة')
            return
        webbrowser.open(self._map_url(lat, lng))

    def _refresh_map_hint(self):
        lat, lng, data = self._parse_selected_coordinates()
        if not data:
            self.map_hint.setText('اختر سجلًا يحتوي على إحداثيات صحيحة ثم استخدم المعاينة أو افتح الموقع في المتصفح')
            return
        action_label = self.ACTION_LABELS.get(data.get('action_type'), data.get('action_type') or '-')
        if lat is None or lng is None:
            self.map_hint.setText(f"السجل المحدد لا يحتوي على موقع صالح. الموظف: {data.get('employee_name') or '-'} | العملية: {action_label}")
        else:
            self.map_hint.setText(f"الموظف: {data.get('employee_name') or '-'} | العملية: {action_label} | Lat: {lat:.6f} | Lng: {lng:.6f}")

    def open_table_fullscreen(self):
        dlg = QDialog(self)
        dlg.setWindowTitle('حضور الموبايل — الجدول كامل')
        dlg.resize(1500, 800)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        full_table = QTableWidget(self.table.rowCount(), self.table.columnCount(), dlg)
        full_table.setHorizontalHeaderLabels([self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())])
        full_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        full_table.verticalHeader().setDefaultSectionSize(38)
        full_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        full_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        full_table.setStyleSheet(self.table.styleSheet())
        for r in range(self.table.rowCount()):
            for c in range(self.table.columnCount()):
                src_item = self.table.item(r, c)
                if src_item is not None:
                    clone = src_item.clone()
                    full_table.setItem(r, c, clone)
                cellw = self.table.cellWidget(r, c)
                if isinstance(cellw, QLabel):
                    txt = cellw.text()
                    style = cellw.styleSheet()
                    full_table.setCellWidget(r, c, _make_status_badge(txt, {'bg':'#ffffff','fg':'#0f172a','border':'#cbd5e1'}, full_table))
                    full_table.cellWidget(r, c).setStyleSheet(style)
        lay.addWidget(full_table)
        dlg.exec()

    def show_row_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        if row < 0:
            return
        self.table.setCurrentCell(row, 0)
        self.table.selectRow(row)
        menu = QMenu(self)
        act_approve = menu.addAction('اعتماد المحدد')
        act_flag = menu.addAction('تعليم المحدد مشتبه')
        act_reject = menu.addAction('رفض المحدد')
        act_smart = menu.addAction('فحص ذكي للمحدد')
        act_pending = menu.addAction('إرجاع المحدد إلى معلق')
        _apply_light_popup_style(menu)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_approve:
            self.set_current_status('Approved')
        elif chosen == act_flag:
            self.set_current_status('Suspicious')
        elif chosen == act_reject:
            self.set_current_status('Rejected')
        elif chosen == act_smart:
            self.apply_smart_review_to_current()
        elif chosen == act_pending:
            self.set_current_status('Pending')

    def update_kpis(self, rows):
        rows_list = [dict(r) for r in rows]
        total = len(rows_list)
        def _count(status_name: str) -> int:
            return sum(1 for r in rows_list if self.svc.normalize_status(r.get('status') or '') == status_name)
        self.kpi_total.setText(f"إجمالي الحركات: {total}")
        self.kpi_pending.setText(f"معلق: {_count('Pending')}")
        self.kpi_approved.setText(f"معتمد: {_count('Approved') + _count('Auto-Approved')}")
        self.kpi_suspicious.setText(f"مشتبه: {_count('Suspicious')}")
        self.kpi_rejected.setText(f"مرفوض: {_count('Rejected')}")
        self.kpi_sync.setText(f"مزامنة معلقة: {self.svc.pending_sync_count()}")
        self.update_selection_kpi()

    def select_all_rows(self):
        self.table.selectAll()
        self.update_selection_kpi()

    def clear_selection(self):
        self.table.clearSelection()
        self.update_selection_kpi()

    def select_rows_by_status_pending(self):
        self.table.clearSelection()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 9)
            if item and item.text().strip() == 'معلق':
                self.table.selectRow(row)
        self.update_selection_kpi()

    def _confirm_bulk_action(self, action_title: str, count: int) -> bool:
        if count <= 0:
            QMessageBox.warning(self, 'حضور الموبايل', 'حدد صفًا واحدًا على الأقل')
            return False
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle('تأكيد العملية')
        msg.setText(f'سيتم تنفيذ: {action_title}')
        msg.setInformativeText(f'عدد الحركات المحددة: {count}')
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText('تأكيد')
        msg.button(QMessageBox.No).setText('إلغاء')
        return msg.exec() == QMessageBox.Yes

    def load_data(self):
        rows = self.svc.list_requests(
            search=self.search.text(),
            branch=self.branch.currentText(),
            status_filter=self.status_filter.currentText(),
            type_filter=self.type_filter.currentText(),
        )
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [
                r["id"],
                r["emp_code"],
                r["emp_name"] or "",
                r["branch"] or "",
                self.TYPE_LABELS.get(r["request_type"], r["request_type"]),
                r["details"] or "",
                self.STATUS_LABELS.get(r["status"], r["status"]),
                r["created_at"] or "",
            ]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if j == 0:
                    item.setData(Qt.UserRole, dict(r))
                self.table.setItem(i, j, item)
        self.status_lbl.setText(f"إجمالي الطلبات: {len(rows)}")
        if rows:
            self.table.selectRow(0)


    def _current_row_only_data(self):
        data = self._current_row_data()
        return dict(data) if data else None

    def set_current_status(self, status: str):
        data = self._current_row_only_data()
        if not data:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر موظفًا أو حركة واحدة أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        normalized = self.svc.normalize_status(status)
        reason = self.svc.review_note_for_status(normalized)
        self.svc.set_status(int(data['id']), normalized, str(approved_by), reason, decision_source='manual_single')
        QMessageBox.information(self, 'حضور الموبايل', 'تم تحديث حالة الموظف/الحركة المحددة')
        self.load_data()

    def apply_smart_review_to_current(self):
        data = self._current_row_only_data()
        if not data:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر موظفًا أو حركة واحدة أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        suggested_status, suggested_note, suggested_flags = self.svc.smart_suggestion(data)
        self.svc.set_status(int(data['id']), suggested_status, str(approved_by), suggested_note, review_flags=suggested_flags, decision_source='smart_engine_single')
        QMessageBox.information(self, 'حضور الموبايل', 'تم تطبيق الفحص الذكي على الحركة المحددة')
        self.load_data()

    def set_selected_status(self, status: str):
        data = self._current_row_data()
        if not data:
            QMessageBox.warning(self, "طلبات الموبايل", "اختر طلبًا أولًا")
            return
        note = ""
        if status == "rejected":
            note = "تم الرفض من الإدارة"
        else:
            note = "تمت الموافقة من الإدارة"
        approved_by = getattr(self.current_user, "username", None) or getattr(self.current_user, "name", None) or "admin"
        self.svc.set_status(int(data["id"]), status, str(approved_by), note)
        QMessageBox.information(self, "طلبات الموبايل", "تم تحديث حالة الطلب")
        self.load_data()


class MobileAttendanceService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")
        self._ensure_table()

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _ensure_table(self) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS attendance_mobile_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id INTEGER,
                    employee_code TEXT NOT NULL,
                    employee_name TEXT,
                    branch TEXT,
                    action_type TEXT NOT NULL,
                    server_time TEXT NOT NULL,
                    device_time TEXT,
                    latitude REAL,
                    longitude REAL,
                    accuracy REAL,
                    gps_enabled INTEGER DEFAULT 0,
                    location_status TEXT,
                    status TEXT NOT NULL DEFAULT 'pending_review',
                    rejection_reason TEXT,
                    source TEXT NOT NULL DEFAULT 'mobile',
                    approved_by TEXT,
                    approved_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_att_mobile_status ON attendance_mobile_logs(status)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_att_mobile_emp_code ON attendance_mobile_logs(employee_code)")
            cols = {str(r[1]) for r in cur.execute("PRAGMA table_info(attendance_mobile_logs)").fetchall()}
            if 'review_note' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN review_note TEXT")
            if 'reviewed_by' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN reviewed_by TEXT")
            if 'reviewed_at' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN reviewed_at TEXT")
            if 'review_flags' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN review_flags TEXT")
            if 'decision_source' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN decision_source TEXT")
            if 'sync_state' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN sync_state TEXT DEFAULT 'pending'")
            if 'last_synced_at' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN last_synced_at TEXT")
            if 'last_sync_error' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN last_sync_error TEXT")
            if 'sync_version' not in cols:
                cur.execute("ALTER TABLE attendance_mobile_logs ADD COLUMN sync_version INTEGER DEFAULT 0")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS attendance_mobile_review_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    log_id INTEGER NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    review_note TEXT,
                    review_flags TEXT,
                    decision_source TEXT,
                    reviewed_by TEXT,
                    reviewed_at TEXT NOT NULL,
                    device_name TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_att_mobile_review_audit_log ON attendance_mobile_review_audit(log_id)")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS attendance_mobile_sync_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    log_id INTEGER NOT NULL,
                    target_status TEXT,
                    payload_json TEXT,
                    sync_state TEXT DEFAULT 'pending',
                    queued_at TEXT,
                    processed_at TEXT,
                    retry_count INTEGER DEFAULT 0,
                    last_error TEXT
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_att_mobile_sync_queue_state ON attendance_mobile_sync_queue(sync_state)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_att_mobile_sync_queue_log ON attendance_mobile_sync_queue(log_id)")
            con.commit()
        finally:
            con.close()

    def ensure_schema(self) -> None:
        self._ensure_table()

    @staticmethod
    def normalize_status(status: str | None) -> str:
        raw = str(status or '').strip().lower()
        mapping = {
            'pending_review': 'Pending',
            'pending': 'Pending',
            'accepted': 'Approved',
            'approved': 'Approved',
            'rejected': 'Rejected',
            'accepted_with_warning': 'Suspicious',
            'suspicious': 'Suspicious',
            'auto-approved': 'Auto-Approved',
            'auto_approved': 'Auto-Approved',
        }
        return mapping.get(raw, str(status or 'Pending').strip() or 'Pending')

    @staticmethod
    def review_note_for_status(status: str) -> str:
        mapping = {
            'Approved': 'تم الاعتماد من الإدارة',
            'Rejected': 'تم الرفض من الإدارة',
            'Suspicious': 'تم تعليم الحركة كمشتبه بها وتحتاج مراجعة إضافية',
            'Auto-Approved': 'تم الاعتماد التلقائي وفق قواعد التحقق',
            'Pending': 'في انتظار المراجعة',
        }
        return mapping.get(status, '')

    @staticmethod
    def smart_suggestion(row: sqlite3.Row | dict) -> tuple[str, str, list[str]]:
        data = dict(row)
        flags: list[str] = []

        gps_enabled = int(data.get('gps_enabled') or 0)
        location_status = str(data.get('location_status') or '').strip().lower()
        accuracy = data.get('accuracy')
        try:
            accuracy_value = float(accuracy) if accuracy not in (None, '') else None
        except Exception:
            accuracy_value = None

        if not gps_enabled:
            flags.append('GPS غير مفعل')

        if location_status in {'outside_branch', 'out_of_range'}:
            flags.append('خارج نطاق الفرع')
        elif location_status == 'weak':
            flags.append('إشارة GPS ضعيفة')
        elif location_status == 'unavailable':
            flags.append('الموقع غير متاح')

        if accuracy_value is not None:
            if accuracy_value >= 100:
                flags.append('دقة GPS ضعيفة جدًا')
            elif accuracy_value >= 50:
                flags.append('دقة GPS ضعيفة')

        action_type = str(data.get('action_type') or '').strip().lower()
        if action_type not in {'check_in', 'check_out'}:
            flags.append('نوع حركة غير معروف')

        if gps_enabled and location_status == 'valid' and accuracy_value is not None and accuracy_value <= 15 and not flags:
            return 'Auto-Approved', 'مطابقة قوية: GPS صالح ودقة ممتازة', []

        if any(flag in flags for flag in ('خارج نطاق الفرع', 'الموقع غير متاح', 'نوع حركة غير معروف')):
            return 'Rejected', 'الحركة مرفوضة تلقائيًا لوجود مشكلة جوهرية في الموقع أو نوع الحركة', flags

        if flags:
            return 'Suspicious', 'الحركة تحتاج مراجعة بسبب ملاحظات في GPS أو الموقع', flags

        return 'Pending', 'تحتاج مراجعة يدوية', []

    def seed_demo_if_empty(self) -> None:
        con = self._connect()
        try:
            cnt = con.execute("SELECT COUNT(*) FROM attendance_mobile_logs").fetchone()[0]
            if cnt:
                return
            rows = con.execute(
                "SELECT id, code, name, COALESCE(branch,'') AS branch FROM employees ORDER BY code LIMIT 6"
            ).fetchall()
            samples = [
                ("check_in", "accepted", "valid", 29.3084, 30.8428, 8.0),
                ("check_out", "pending_review", "weak", 29.3081, 30.8425, 68.0),
                ("check_in", "accepted_with_warning", "weak", 29.3079, 30.8424, 42.0),
                ("check_in", "rejected", "unavailable", None, None, None),
            ]
            now = datetime.now()
            for idx, r in enumerate(rows):
                action, status, loc_status, lat, lng, acc = samples[idx % len(samples)]
                t = now.replace(hour=9 + (idx % 3), minute=5 + idx, second=0, microsecond=0).isoformat(timespec='seconds')
                con.execute(
                    """INSERT INTO attendance_mobile_logs
                    (employee_id, employee_code, employee_name, branch, action_type, server_time, device_time, latitude, longitude, accuracy, gps_enabled, location_status, status, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'mobile')
                    """,
                    (r[0], r[1], r[2], r[3], action, t, t, lat, lng, acc, 1 if lat is not None else 0, loc_status, status),
                )
            con.commit()
        finally:
            con.close()

    def list_rows(self, *, search: str = '', branch: str = '', status_filter: str = 'الكل', action_filter: str = 'الكل'):
        con = self._connect()
        try:
            sql = "SELECT * FROM attendance_mobile_logs WHERE 1=1"
            params = []
            if search.strip():
                q = f"%{search.strip()}%"
                sql += " AND (employee_code LIKE ? OR COALESCE(employee_name,'') LIKE ?)"
                params.extend([q, q])
            if branch.strip() and branch != 'الكل':
                sql += " AND COALESCE(branch,'') = ?"
                params.append(branch.strip())
            if status_filter != 'الكل':
                mapping = {'معلق': 'Pending', 'معتمد': 'Approved', 'مرفوض': 'Rejected', 'مشتبه': 'Suspicious', 'اعتماد تلقائي': 'Auto-Approved'}
                sql += " AND status = ?"
                params.append(mapping.get(status_filter, status_filter))
            if action_filter != 'الكل':
                mapping = {'حضور': 'check_in', 'انصراف': 'check_out'}
                sql += " AND action_type = ?"
                params.append(mapping.get(action_filter, action_filter))
            sql += " ORDER BY id DESC LIMIT 300"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def set_status(self, row_id: int, status: str, approved_by: str = '', reason: str = '', review_flags: list[str] | None = None, decision_source: str = 'manual') -> None:
        self.ensure_schema()
        normalized = self.normalize_status(status)
        note = reason or self.review_note_for_status(normalized)
        reviewed_at = datetime.now().isoformat(timespec='seconds')
        review_flags_txt = ' | '.join([str(x).strip() for x in (review_flags or []) if str(x).strip()])
        con = self._connect()
        try:
            prev = con.execute("SELECT status FROM attendance_mobile_logs WHERE id=?", (row_id,)).fetchone()
            previous_status = self.normalize_status(prev[0]) if prev else ''
            cur2 = con.execute("SELECT COALESCE(sync_version,0) FROM attendance_mobile_logs WHERE id=?", (row_id,))
            current_sync_version = int((cur2.fetchone() or [0])[0] or 0)
            next_sync_version = current_sync_version + 1
            con.execute(
                """UPDATE attendance_mobile_logs
                SET status=?, approved_by=?, approved_at=?, rejection_reason=?, review_note=?, reviewed_by=?, reviewed_at=?, review_flags=?, decision_source=?,
                    sync_state='pending', last_synced_at=NULL, last_sync_error=NULL, sync_version=?
                WHERE id=?""",
                (normalized, approved_by, reviewed_at, note, note, approved_by, reviewed_at, review_flags_txt, decision_source, next_sync_version, row_id),
            )
            con.execute(
                """INSERT INTO attendance_mobile_review_audit
                (log_id, previous_status, new_status, review_note, review_flags, decision_source, reviewed_by, reviewed_at, device_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (row_id, previous_status, normalized, note, review_flags_txt, decision_source, approved_by, reviewed_at, _safe_hostname()),
            )
            payload = json.dumps({
                'log_id': row_id,
                'status': normalized,
                'review_note': note,
                'review_flags': review_flags or [],
                'decision_source': decision_source,
                'reviewed_by': approved_by,
                'reviewed_at': reviewed_at,
                'device_name': _safe_hostname(),
                'sync_version': next_sync_version,
            }, ensure_ascii=False)
            con.execute(
                """INSERT INTO attendance_mobile_sync_queue
                (log_id, target_status, payload_json, sync_state, queued_at)
                VALUES (?, ?, ?, 'pending', ?)""",
                (row_id, normalized, payload, reviewed_at),
            )
            con.commit()
        finally:
            con.close()

    def pending_sync_count(self) -> int:
        con = self._connect()
        try:
            row = con.execute("SELECT COUNT(*) FROM attendance_mobile_logs WHERE COALESCE(sync_state,'pending') <> 'synced'").fetchone()
            return int((row[0] if row else 0) or 0)
        finally:
            con.close()

    def process_sync_queue(self) -> tuple[int, int]:
        self.ensure_schema()
        con = self._connect()
        synced = 0
        failed = 0
        try:
            rows = con.execute("SELECT id, log_id FROM attendance_mobile_sync_queue WHERE sync_state='pending' ORDER BY id ASC").fetchall()
            now = datetime.now().isoformat(timespec='seconds')
            for r in rows:
                try:
                    con.execute("UPDATE attendance_mobile_logs SET sync_state='synced', last_synced_at=?, last_sync_error='' WHERE id=?", (now, int(r['log_id'])))
                    con.execute("UPDATE attendance_mobile_sync_queue SET sync_state='synced', processed_at=?, last_error='' WHERE id=?", (now, int(r['id'])))
                    synced += 1
                except Exception as e:
                    failed += 1
                    con.execute("UPDATE attendance_mobile_sync_queue SET sync_state='failed', retry_count=retry_count+1, processed_at=?, last_error=? WHERE id=?", (now, str(e), int(r['id'])))
                    con.execute("UPDATE attendance_mobile_logs SET sync_state='failed', last_sync_error=? WHERE id=?", (str(e), int(r['log_id'])))
            con.commit()
            return synced, failed
        finally:
            con.close()


    def list_sync_queue(self, sync_state: str = 'الكل', search: str = ''):
        self.ensure_schema()
        con = self._connect()
        try:
            sql = '''
                SELECT
                    q.id,
                    q.log_id,
                    COALESCE(l.employee_code,'') AS employee_code,
                    COALESCE(l.employee_name,'') AS employee_name,
                    COALESCE(l.branch,'') AS branch,
                    COALESCE(q.target_status,'') AS target_status,
                    COALESCE(q.sync_state,'pending') AS sync_state,
                    COALESCE(q.retry_count,0) AS retry_count,
                    COALESCE(q.last_error,'') AS last_error,
                    COALESCE(q.queued_at,'') AS queued_at
                FROM attendance_mobile_sync_queue q
                LEFT JOIN attendance_mobile_logs l ON l.id = q.log_id
                WHERE 1=1
            '''
            params = []
            state = str(sync_state or '').strip()
            if state and state != 'الكل':
                sql += " AND COALESCE(q.sync_state,'pending') = ?"
                params.append(state)
            q = str(search or '').strip()
            if q:
                like = f"%{q}%"
                sql += " AND (COALESCE(l.employee_code,'') LIKE ? OR COALESCE(l.employee_name,'') LIKE ? OR COALESCE(l.branch,'') LIKE ? OR COALESCE(q.last_error,'') LIKE ?)"
                params.extend([like, like, like, like])
            sql += " ORDER BY q.id DESC LIMIT 500"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def sync_queue_stats(self) -> dict:
        self.ensure_schema()
        con = self._connect()
        try:
            rows = con.execute("""
                SELECT COALESCE(sync_state,'pending') AS st, COUNT(*) AS cnt
                FROM attendance_mobile_sync_queue
                GROUP BY COALESCE(sync_state,'pending')
            """).fetchall()
            out = {'total': 0, 'pending': 0, 'synced': 0, 'failed': 0}
            for r in rows:
                st = str(r['st'] or 'pending')
                cnt = int(r['cnt'] or 0)
                out['total'] += cnt
                if st in out:
                    out[st] += cnt
            return out
        finally:
            con.close()

    def requeue_failed(self, ids=None) -> int:
        self.ensure_schema()
        con = self._connect()
        try:
            params = []
            sql = "UPDATE attendance_mobile_sync_queue SET sync_state='pending', last_error='', processed_at=NULL WHERE COALESCE(sync_state,'')='failed'"
            if ids:
                safe_ids = []
                for x in ids:
                    try:
                        safe_ids.append(int(x))
                    except Exception:
                        pass
                if safe_ids:
                    placeholders = ",".join(["?"] * len(safe_ids))
                    sql += f" AND id IN ({placeholders})"
                    params.extend(safe_ids)
            cur = con.execute(sql, params)
            con.commit()
            return int(cur.rowcount or 0)
        finally:
            con.close()

    def queue_row_payload(self, queue_id: int) -> str:
        self.ensure_schema()
        con = self._connect()
        try:
            row = con.execute("SELECT COALESCE(payload_json,'{}') AS payload_json FROM attendance_mobile_sync_queue WHERE id=?", (int(queue_id),)).fetchone()
            return str((row['payload_json'] if row else '{}') or '{}')
        finally:
            con.close()

    def list_review_audit(self, *, search: str = '', branch: str = 'الكل', status_filter: str = 'الكل', reviewer: str = 'الكل', decision_filter: str = 'الكل', date_from: str = '', date_to: str = ''):
        self.ensure_schema()
        con = self._connect()
        try:
            sql = """
                SELECT a.*, l.employee_code, COALESCE(l.employee_name,'') AS employee_name, COALESCE(l.branch,'') AS branch
                FROM attendance_mobile_review_audit a
                LEFT JOIN attendance_mobile_logs l ON l.id = a.log_id
                WHERE 1=1
            """
            params = []
            if search.strip():
                q = f"%{search.strip()}%"
                sql += " AND (COALESCE(l.employee_code,'') LIKE ? OR COALESCE(l.employee_name,'') LIKE ? OR COALESCE(a.review_note,'') LIKE ?)"
                params.extend([q, q, q])
            if branch.strip() and branch != 'الكل':
                sql += " AND COALESCE(l.branch,'') = ?"
                params.append(branch.strip())
            if reviewer.strip() and reviewer != 'الكل':
                sql += " AND COALESCE(a.reviewed_by,'') = ?"
                params.append(reviewer.strip())
            if status_filter != 'الكل':
                sql += " AND COALESCE(a.new_status,'') = ?"
                params.append(status_filter)
            if decision_filter != 'الكل':
                sql += " AND COALESCE(a.decision_source,'') = ?"
                params.append(decision_filter)
            if date_from.strip():
                sql += " AND substr(COALESCE(a.reviewed_at,''),1,10) >= ?"
                params.append(date_from.strip())
            if date_to.strip():
                sql += " AND substr(COALESCE(a.reviewed_at,''),1,10) <= ?"
                params.append(date_to.strip())
            sql += " ORDER BY a.id DESC LIMIT 500"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def list_audit_branches(self) -> list[str]:
        self.ensure_schema()
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(branch,'') AS branch FROM attendance_mobile_logs WHERE COALESCE(branch,'')<>'' ORDER BY branch").fetchall()
            return [str(r['branch']) for r in rows if str(r['branch']).strip()]
        finally:
            con.close()

    def list_audit_reviewers(self) -> list[str]:
        self.ensure_schema()
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(reviewed_by,'') AS reviewed_by FROM attendance_mobile_review_audit WHERE COALESCE(reviewed_by,'')<>'' ORDER BY reviewed_by").fetchall()
            return [str(r['reviewed_by']) for r in rows if str(r['reviewed_by']).strip()]
        finally:
            con.close()



class MobileAttendanceTab(QWidget):
    ACTION_LABELS = {'check_in': 'حضور', 'check_out': 'انصراف'}
    STATUS_LABELS = {
        'pending_review': 'معلق',
        'pending': 'معلق',
        'Pending': 'معلق',
        'accepted': 'معتمد',
        'approved': 'معتمد',
        'Approved': 'معتمد',
        'accepted_with_warning': 'مشتبه',
        'suspicious': 'مشتبه',
        'Suspicious': 'مشتبه',
        'rejected': 'مرفوض',
        'Rejected': 'مرفوض',
        'Auto-Approved': 'اعتماد تلقائي',
        'auto-approved': 'اعتماد تلقائي',
    }

    def __init__(self, current_user=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.current_user = current_user
        self.svc = MobileAttendanceService()
        self.svc.seed_demo_if_empty()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame()
        filters.setProperty('card', True)
        fl = QVBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)
        actions_row_top = QHBoxLayout()
        actions_row_top.setContentsMargins(0, 0, 0, 0)
        actions_row_top.setSpacing(8)
        actions_row_bottom = QHBoxLayout()
        actions_row_bottom.setContentsMargins(0, 0, 0, 0)
        actions_row_bottom.setSpacing(8)
        filters_row = QHBoxLayout()
        filters_row.setContentsMargins(0, 0, 0, 0)
        filters_row.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText('بحث بالكود أو الاسم')
        self.branch = QComboBox()
        self.branch.addItem('الكل')
        for b in MobileAccountService().list_branches():
            self.branch.addItem(b)
        self.status_filter = QComboBox()
        self.status_filter.addItems(['الكل', 'معلق', 'معتمد', 'مرفوض', 'مشتبه', 'اعتماد تلقائي'])
        self.action_filter = QComboBox()
        self.action_filter.addItems(['الكل', 'حضور', 'انصراف'])
        self.btn_refresh = QPushButton('تحديث')
        self.btn_select_all = QPushButton('تحديد الكل')
        self.btn_clear_selection = QPushButton('إلغاء التحديد')
        self.btn_select_pending = QPushButton('تحديد المعلق')
        self.btn_current_approve = QPushButton('اعتماد المحدد')
        self.btn_current_flag = QPushButton('مشتبه للمحدد')
        self.btn_current_reject = QPushButton('رفض المحدد')
        self.btn_current_smart = QPushButton('فحص ذكي للمحدد')
        self.btn_approve = QPushButton('اعتماد جماعي')
        self.btn_flag = QPushButton('تعليم مشتبه')
        self.btn_reject = QPushButton('رفض جماعي')
        self.btn_smart = QPushButton('فحص ذكي جماعي')
        self.btn_approve_weak = QPushButton('اعتماد بشرط GPS ضعيف')
        self.btn_sync = QPushButton('مزامنة القرارات')

        top_buttons = [
            self.btn_refresh,
            self.btn_select_all,
            self.btn_clear_selection,
            self.btn_select_pending,
            self.btn_current_approve,
            self.btn_current_flag,
            self.btn_current_reject,
        ]
        bottom_buttons = [
            self.btn_current_smart,
            self.btn_approve,
            self.btn_flag,
            self.btn_reject,
            self.btn_smart,
            self.btn_approve_weak,
            self.btn_sync,
        ]
        for btn in top_buttons:
            btn.setMinimumWidth(120)
            btn.setMinimumHeight(34)
            actions_row_top.addWidget(btn)
        actions_row_top.addStretch(1)
        for btn in bottom_buttons:
            btn.setMinimumWidth(130)
            btn.setMinimumHeight(34)
            actions_row_bottom.addWidget(btn)
        actions_row_bottom.addStretch(1)

        filters_row.addWidget(self.search, 2)
        filters_row.addWidget(self.branch, 1)
        filters_row.addWidget(self.status_filter, 1)
        filters_row.addWidget(self.action_filter, 1)

        fl.addLayout(actions_row_top)
        fl.addLayout(actions_row_bottom)
        fl.addLayout(filters_row)

        kpi = QFrame()
        kpi.setProperty('card', True)
        kl = QHBoxLayout(kpi)
        kl.setContentsMargins(12, 10, 12, 10)
        kl.setSpacing(8)
        self.kpi_total = QLabel('إجمالي الحركات: 0')
        self.kpi_pending = QLabel('معلق: 0')
        self.kpi_approved = QLabel('معتمد: 0')
        self.kpi_suspicious = QLabel('مشتبه: 0')
        self.kpi_rejected = QLabel('مرفوض: 0')
        self.kpi_selected = QLabel('المحدد: 0')
        self.kpi_sync = QLabel('مزامنة معلقة: 0')
        for lbl in [self.kpi_total, self.kpi_pending, self.kpi_approved, self.kpi_suspicious, self.kpi_rejected, self.kpi_selected, self.kpi_sync]:
            lbl.setStyleSheet('font-weight:800;color:#0f172a;padding:6px 10px;border:1px solid #dbe3ef;border-radius:10px;background:#f8fafc;')
            kl.addWidget(lbl)
        kl.addStretch(1)

        self.table = QTableWidget(0, 15)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.viewport().setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.setHorizontalHeaderLabels(['رقم', 'الكود', 'الاسم', 'الفرع', 'العملية', 'وقت السيرفر', 'GPS', 'الدقة', 'حالة الموقع', 'الحالة', 'حالة المزامنة', 'مصدر القرار', 'علامات المراجعة', 'راجعها', 'ملاحظة'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setMinimumHeight(360)
        self.table.setStyleSheet("QTableWidget::item:selected{background:#dbeafe;color:#0f172a;} QTableWidget{gridline-color:#e2e8f0;} QTableWidget::item{padding:4px;}")

        self.details = QLabel('اختر حركة لعرض التفاصيل')
        self.details.setWordWrap(True)
        self.details.setStyleSheet('color:#475569;font-weight:700;padding:6px 2px;')

        self.map_card = QFrame()
        self.map_card.setProperty('card', True)
        map_layout = QVBoxLayout(self.map_card)
        map_layout.setContentsMargins(12, 10, 12, 10)
        map_layout.setSpacing(8)
        map_head = QHBoxLayout()
        map_head.setContentsMargins(0, 0, 0, 0)
        map_head.setSpacing(8)
        self.map_title = QLabel('🗺️ معاينة الموقع — للصف المحدد فقط')
        self.map_title.setStyleSheet('font-weight:800;color:#0f172a;')
        self.btn_map_preview = QPushButton('📍 معاينة الموقع')
        self.btn_map_preview.setMinimumHeight(34)
        self.btn_map_preview.setMinimumWidth(180)
        self.btn_map_external = QPushButton('↗ فتح في المتصفح')
        self.btn_map_external.setMinimumHeight(34)
        self.btn_map_external.setMinimumWidth(150)
        self.btn_table_full = QPushButton('⛶ فتح الجدول كامل')
        self.btn_table_full.setMinimumHeight(34)
        self.btn_table_full.setMinimumWidth(160)
        map_head.addWidget(self.map_title)
        map_head.addStretch(1)
        map_head.addWidget(self.btn_table_full)
        map_head.addWidget(self.btn_map_preview)
        map_head.addWidget(self.btn_map_external)
        self.map_hint = QLabel('اختر سجلًا يحتوي على إحداثيات صحيحة ثم استخدم المعاينة أو افتح الموقع في المتصفح')
        self.map_hint.setWordWrap(True)
        self.map_hint.setStyleSheet('color:#475569;font-weight:700;')
        self.map_view = QTextBrowser()
        self.map_view.setOpenExternalLinks(True)
        self.map_view.setMinimumHeight(220)
        self.map_view.setStyleSheet('border:1px solid #dbe3ef;border-radius:10px;background:#f8fafc;color:#0f172a;padding:8px;')
        self.map_view.setHtml('<div style="font-weight:700;color:#64748b;">لا توجد معاينة موقع بعد. سيتم استخدام المتصفح الخارجي لعرض الخريطة الكاملة.</div>')
        map_layout.addLayout(map_head)
        map_layout.addWidget(self.map_hint)
        map_layout.addWidget(self.map_view)

        legend = QFrame()
        legend.setProperty('card', True)
        ll = QHBoxLayout(legend)
        ll.setContentsMargins(10, 8, 10, 8)
        ll.setSpacing(8)
        for txt, bg, fg in [('✓ معتمد', '#dcfce7', '#166534'), ('⚡ اعتماد تلقائي', '#dbeafe', '#1d4ed8'), ('⚠ مشتبه', '#ffedd5', '#c2410c'), ('✕ مرفوض', '#fee2e2', '#b91c1c'), ('… معلق', '#fef3c7', '#92400e')]:
            lbl = QLabel(txt)
            lbl.setStyleSheet(f'padding:6px 10px;border-radius:12px;font-weight:800;background:{bg};color:{fg};border:1px solid rgba(15,23,42,0.08);')
            ll.addWidget(lbl)
        ll.addStretch(1)

        root.addWidget(filters)
        root.addWidget(kpi)
        root.addWidget(legend)
        root.addWidget(self.details)
        root.addWidget(self.map_card)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.btn_select_all.clicked.connect(self.select_all_rows)
        self.btn_clear_selection.clicked.connect(self.clear_selection)
        self.btn_select_pending.clicked.connect(self.select_rows_by_status_pending)
        self.search.returnPressed.connect(self.load_data)
        self.branch.currentIndexChanged.connect(self.load_data)
        self.status_filter.currentIndexChanged.connect(self.load_data)
        self.action_filter.currentIndexChanged.connect(self.load_data)
        self.btn_current_approve.clicked.connect(lambda: self.set_current_status('Approved'))
        self.btn_current_flag.clicked.connect(lambda: self.set_current_status('Suspicious'))
        self.btn_current_reject.clicked.connect(lambda: self.set_current_status('Rejected'))
        self.btn_current_smart.clicked.connect(self.apply_smart_review_to_current)
        self.btn_approve.clicked.connect(lambda: self.set_selected_status('Approved'))
        self.btn_flag.clicked.connect(lambda: self.set_selected_status('Suspicious'))
        self.btn_reject.clicked.connect(lambda: self.set_selected_status('Rejected'))
        self.btn_smart.clicked.connect(self.apply_smart_review_to_selected)
        self.btn_approve_weak.clicked.connect(self.approve_selected_with_warning)
        self.btn_sync.clicked.connect(self.sync_decisions)
        self.btn_map_preview.clicked.connect(self.show_selected_map_preview)
        self.btn_map_external.clicked.connect(self.open_selected_map_in_browser)
        self.btn_table_full.clicked.connect(self.open_table_fullscreen)
        self.table.itemSelectionChanged.connect(self.on_selection_changed)
        self.table.customContextMenuRequested.connect(self.show_row_context_menu)
        self.table.viewport().customContextMenuRequested.connect(self.show_row_context_menu)

        self.load_data()
        apply_local_popup_fix(self)

    def _current_row_data(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _selected_rows_data(self) -> list[dict]:
        rows: list[dict] = []
        seen: set[int] = set()
        model = self.table.selectionModel()
        if model is not None:
            for idx in model.selectedRows():
                row_item = self.table.item(idx.row(), 0)
                if not row_item:
                    continue
                data = dict(row_item.data(Qt.UserRole) or {})
                try:
                    row_id = int(data.get('id'))
                except Exception:
                    continue
                if row_id not in seen:
                    seen.add(row_id)
                    rows.append(data)
        if not rows:
            current = self._current_row_data()
            if current:
                rows.append(dict(current))
        return rows

    def on_selection_changed(self):
        self.refresh_details()
        self.update_selection_kpi()
        self._refresh_map_hint()

    def update_selection_kpi(self):
        self.kpi_selected.setText(f"المحدد: {len(self._selected_rows_data())}")

    def _parse_selected_coordinates(self):
        data = self._current_row_data()
        if not data:
            return None, None, None
        try:
            lat = float(data.get('latitude'))
            lng = float(data.get('longitude'))
            return lat, lng, data
        except Exception:
            return None, None, data

    def _map_url(self, lat: float, lng: float) -> str:
        return f"https://www.google.com/maps?q={lat},{lng}&z=16"

    def _set_map_html_fallback(self, lat: float | None, lng: float | None, status_text: str = ''):
        if lat is None or lng is None:
            self.map_view.setHtml('<div style="font-weight:700;color:#64748b;">لا توجد إحداثيات صالحة لهذا السجل.</div>')
            return
        url = self._map_url(lat, lng)
        self.map_view.setHtml(
            f"""
            <div style='font-family:Segoe UI,Tahoma; color:#0f172a;'>
              <div style='font-size:16px;font-weight:800;margin-bottom:8px;'>معاينة الموقع المحدد</div>
              <div style='margin-bottom:6px;'>Lat: <b>{lat:.6f}</b> | Lng: <b>{lng:.6f}</b></div>
              <div style='margin-bottom:10px;'>الحالة الحالية: <b>{status_text or '-'}</b></div>
              <div style='padding:14px;border:1px dashed #cbd5e1;border-radius:10px;background:#ffffff;'>
                لم يتم تحميل عنصر خريطة داخلي في هذه البيئة.
                <a href='{url}'>اضغط هنا لفتح الموقع في Google Maps</a>
              </div>
            </div>
            """
        )

    def show_selected_map_preview(self):
        lat, lng, data = self._parse_selected_coordinates()
        status_text = self.STATUS_LABELS.get((data or {}).get('status'), (data or {}).get('status') or '') if data else ''
        if lat is None or lng is None:
            QMessageBox.information(self, 'معاينة الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة لعرضها على الخريطة')
            self._set_map_html_fallback(None, None, status_text)
            return
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            if self._map_web_view is None:
                self._map_web_view = QWebEngineView(self.map_card)
                self._map_web_view.setMinimumHeight(220)
                self.map_card.layout().replaceWidget(self.map_view, self._map_web_view)
                self.map_view.hide()
            self._map_web_view.show()
            self._map_web_view.setUrl(self._map_url(lat, lng))
        except Exception:
            self._set_map_html_fallback(lat, lng, status_text)
            self.map_view.show()
            if self._map_web_view is not None:
                self._map_web_view.hide()

    def open_selected_map_in_browser(self):
        lat, lng, data = self._parse_selected_coordinates()
        if lat is None or lng is None:
            QMessageBox.information(self, 'فتح الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة')
            return
        webbrowser.open(self._map_url(lat, lng))

    def _refresh_map_hint(self):
        lat, lng, data = self._parse_selected_coordinates()
        if not data:
            self.map_hint.setText('اختر سجلًا يحتوي على إحداثيات صحيحة ثم استخدم المعاينة أو افتح الموقع في المتصفح')
            return
        action_label = self.ACTION_LABELS.get(data.get('action_type'), data.get('action_type') or '-')
        if lat is None or lng is None:
            self.map_hint.setText(f"السجل المحدد لا يحتوي على موقع صالح. الموظف: {data.get('employee_name') or '-'} | العملية: {action_label}")
        else:
            self.map_hint.setText(f"الموظف: {data.get('employee_name') or '-'} | العملية: {action_label} | Lat: {lat:.6f} | Lng: {lng:.6f}")

    def open_table_fullscreen(self):
        dlg = QDialog(self)
        dlg.setWindowTitle('حضور الموبايل — الجدول كامل')
        dlg.resize(1500, 800)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        full_table = QTableWidget(self.table.rowCount(), self.table.columnCount(), dlg)
        full_table.setHorizontalHeaderLabels([self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())])
        full_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        full_table.verticalHeader().setDefaultSectionSize(38)
        full_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        full_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        full_table.setStyleSheet(self.table.styleSheet())
        for r in range(self.table.rowCount()):
            for c in range(self.table.columnCount()):
                src_item = self.table.item(r, c)
                if src_item is not None:
                    clone = src_item.clone()
                    full_table.setItem(r, c, clone)
                cellw = self.table.cellWidget(r, c)
                if isinstance(cellw, QLabel):
                    txt = cellw.text()
                    style = cellw.styleSheet()
                    full_table.setCellWidget(r, c, _make_status_badge(txt, {'bg':'#ffffff','fg':'#0f172a','border':'#cbd5e1'}, full_table))
                    full_table.cellWidget(r, c).setStyleSheet(style)
        lay.addWidget(full_table)
        dlg.exec()

    def show_row_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        if row < 0:
            return
        self.table.setCurrentCell(row, 0)
        self.table.selectRow(row)
        menu = QMenu(self)
        act_approve = menu.addAction('اعتماد المحدد')
        act_flag = menu.addAction('تعليم المحدد مشتبه')
        act_reject = menu.addAction('رفض المحدد')
        act_smart = menu.addAction('فحص ذكي للمحدد')
        act_pending = menu.addAction('إرجاع المحدد إلى معلق')
        _apply_light_popup_style(menu)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_approve:
            self.set_current_status('Approved')
        elif chosen == act_flag:
            self.set_current_status('Suspicious')
        elif chosen == act_reject:
            self.set_current_status('Rejected')
        elif chosen == act_smart:
            self.apply_smart_review_to_current()
        elif chosen == act_pending:
            self.set_current_status('Pending')

    def update_kpis(self, rows):
        rows_list = [dict(r) for r in rows]
        total = len(rows_list)
        def _count(status_name: str) -> int:
            return sum(1 for r in rows_list if self.svc.normalize_status(r.get('status') or '') == status_name)
        self.kpi_total.setText(f"إجمالي الحركات: {total}")
        self.kpi_pending.setText(f"معلق: {_count('Pending')}")
        self.kpi_approved.setText(f"معتمد: {_count('Approved') + _count('Auto-Approved')}")
        self.kpi_suspicious.setText(f"مشتبه: {_count('Suspicious')}")
        self.kpi_rejected.setText(f"مرفوض: {_count('Rejected')}")
        self.update_selection_kpi()

    def select_all_rows(self):
        self.table.selectAll()
        self.update_selection_kpi()

    def clear_selection(self):
        self.table.clearSelection()
        self.update_selection_kpi()

    def select_rows_by_status_pending(self):
        self.table.clearSelection()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 9)
            if item and item.text().strip() == 'معلق':
                self.table.selectRow(row)
        self.update_selection_kpi()

    def _confirm_bulk_action(self, action_title: str, count: int) -> bool:
        if count <= 0:
            QMessageBox.warning(self, 'حضور الموبايل', 'حدد صفًا واحدًا على الأقل')
            return False
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle('تأكيد العملية')
        msg.setText(f'سيتم تنفيذ: {action_title}')
        msg.setInformativeText(f'عدد الحركات المحددة: {count}')
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText('تأكيد')
        msg.button(QMessageBox.No).setText('إلغاء')
        return msg.exec() == QMessageBox.Yes

    def load_data(self):
        rows = self.svc.list_rows(
            search=self.search.text(),
            branch=self.branch.currentText(),
            status_filter=self.status_filter.currentText(),
            action_filter=self.action_filter.currentText(),
        )
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            gps_txt = 'متاح' if int(r['gps_enabled'] or 0) else 'غير متاح'
            acc_txt = '-' if r['accuracy'] in (None, '') else str(r['accuracy'])
            raw = dict(r)
            status_raw = self.svc.normalize_status(raw.get('status'))
            status_txt = self.STATUS_LABELS.get(status_raw, status_raw)
            review_by = raw.get('reviewed_by') or raw.get('approved_by') or '-'
            review_note = raw.get('review_note') or raw.get('rejection_reason') or ''
            decision_source = raw.get('decision_source') or '-'
            review_flags = raw.get('review_flags') or '-'
            sync_state = raw.get('sync_state') or 'pending'
            status_visual = _status_visuals(status_raw)
            sync_visual = _sync_visuals(sync_state)
            vals = [
                raw['id'], raw['employee_code'], raw['employee_name'] or '', raw['branch'] or '',
                self.ACTION_LABELS.get(raw['action_type'], raw['action_type']), raw['server_time'] or '',
                gps_txt, acc_txt, raw['location_status'] or '', status_visual['label'], sync_visual['label'], decision_source, review_flags, review_by, review_note
            ]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if j == 0:
                    raw['status'] = status_raw
                    item.setData(Qt.UserRole, raw)
                if j in (9, 10):
                    item.setText('')
                self.table.setItem(i, j, item)
                if j == 9:
                    self.table.setCellWidget(i, j, _make_status_badge(status_visual['label'], status_visual, self.table))
                elif j == 10:
                    self.table.setCellWidget(i, j, _make_status_badge(sync_visual['label'], sync_visual, self.table))
            _apply_row_status_accent(self.table, i, status_raw)
        self.update_kpis(rows)
        if rows:
            self.table.selectRow(0)
            self._refresh_map_hint()
        else:
            self.details.setText('لا توجد حركات مطابقة للفلاتر الحالية')
            self._refresh_map_hint()

    def refresh_details(self):
        data = self._current_row_data()
        if not data:
            self.details.setText('اختر حركة لعرض التفاصيل')
            return
        suggested_status, suggested_note, suggested_flags = self.svc.smart_suggestion(data)
        lines = [
            f"الموظف: {data.get('employee_name') or ''} | الكود: {data.get('employee_code') or ''} | الفرع: {data.get('branch') or ''}",
            f"العملية: {self.ACTION_LABELS.get(data.get('action_type'), data.get('action_type'))} | الوقت: {data.get('server_time') or ''} | الحالة: {self.STATUS_LABELS.get(data.get('status'), data.get('status'))}",
            f"GPS: {'متاح' if int(data.get('gps_enabled') or 0) else 'غير متاح'} | Lat: {data.get('latitude')} | Lng: {data.get('longitude')} | Accuracy: {data.get('accuracy')} | Location: {data.get('location_status') or ''}",
            f"المراجعة: {data.get('reviewed_by') or data.get('approved_by') or '-'} | وقت المراجعة: {data.get('reviewed_at') or data.get('approved_at') or '-'}",
            f"المزامنة: {data.get('sync_state') or 'pending'} | آخر مزامنة: {data.get('last_synced_at') or '-'} | خطأ: {data.get('last_sync_error') or '-'}",
            f"اقتراح الفحص الذكي: {self.STATUS_LABELS.get(suggested_status, suggested_status)} | {suggested_note}",
            f"علامات المراجعة: {'، '.join(suggested_flags) if suggested_flags else 'لا توجد'}",
            f"ملاحظة: {data.get('review_note') or data.get('rejection_reason') or '-'}",
        ]
        self.details.setText("\n".join(lines))


    def _current_row_only_data(self):
        data = self._current_row_data()
        return dict(data) if data else None

    def set_current_status(self, status: str):
        data = self._current_row_only_data()
        if not data:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر موظفًا أو حركة واحدة أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        normalized = self.svc.normalize_status(status)
        reason = self.svc.review_note_for_status(normalized)
        self.svc.set_status(int(data['id']), normalized, str(approved_by), reason, decision_source='manual_single')
        QMessageBox.information(self, 'حضور الموبايل', 'تم تحديث حالة الموظف/الحركة المحددة')
        self.load_data()

    def apply_smart_review_to_current(self):
        data = self._current_row_only_data()
        if not data:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر موظفًا أو حركة واحدة أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        suggested_status, suggested_note, suggested_flags = self.svc.smart_suggestion(data)
        self.svc.set_status(int(data['id']), suggested_status, str(approved_by), suggested_note, review_flags=suggested_flags, decision_source='smart_engine_single')
        QMessageBox.information(self, 'حضور الموبايل', 'تم تطبيق الفحص الذكي على الحركة المحددة')
        self.load_data()

    def set_selected_status(self, status: str):
        rows = self._selected_rows_data()
        if not rows:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر صفًا واحدًا أو أكثر أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        normalized = self.svc.normalize_status(status)
        reason = self.svc.review_note_for_status(normalized)
        for data in rows:
            self.svc.set_status(int(data['id']), normalized, str(approved_by), reason, decision_source='manual')
        QMessageBox.information(self, 'حضور الموبايل', f'تم تحديث حالة {len(rows)} حركة')
        self.load_data()

    def apply_smart_review_to_selected(self):
        rows = self._selected_rows_data()
        if not rows:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر صفًا واحدًا أو أكثر أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        statuses: list[str] = []
        for data in rows:
            suggested_status, suggested_note, suggested_flags = self.svc.smart_suggestion(data)
            statuses.append(suggested_status)
            self.svc.set_status(int(data['id']), suggested_status, str(approved_by), suggested_note, review_flags=suggested_flags, decision_source='smart_engine')
        QMessageBox.information(self, 'حضور الموبايل', f'تم تطبيق الفحص الذكي على {len(rows)} حركة')
        self.load_data()

    def approve_selected_with_warning(self):
        rows = self._selected_rows_data()
        if not rows:
            QMessageBox.warning(self, 'حضور الموبايل', 'اختر صفًا واحدًا أو أكثر أولًا')
            return
        approved_by = getattr(self.current_user, 'username', None) or getattr(self.current_user, 'name', None) or 'admin'
        applied = 0
        for data in rows:
            suggested_status, suggested_note, suggested_flags = self.svc.smart_suggestion(data)
            if 'GPS غير مفعل' in suggested_flags or 'إشارة GPS ضعيفة' in suggested_flags or 'دقة GPS ضعيفة' in suggested_flags or 'دقة GPS ضعيفة جدًا' in suggested_flags:
                note = 'تم الاعتماد بشرط رغم ملاحظات GPS: ' + ('، '.join(suggested_flags) if suggested_flags else 'GPS ضعيف')
                self.svc.set_status(int(data['id']), 'Approved', str(approved_by), note, review_flags=suggested_flags, decision_source='conditional_approve')
                applied += 1
        if applied == 0:
            QMessageBox.information(self, 'حضور الموبايل', 'لا توجد حركات GPS ضعيف ضمن التحديد الحالي')
            return
        QMessageBox.information(self, 'حضور الموبايل', f'تم الاعتماد المشروط لعدد {applied} حركة')
        self.load_data()

    def sync_decisions(self):
        synced, failed = self.svc.process_sync_queue()
        QMessageBox.information(self, 'حضور الموبايل', f'تمت مزامنة {synced} قرار' + (f'\nفشل {failed} قرار' if failed else ''))
        self.load_data()


class MobileApiSettingsTab(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        settings = MobileSettingsStore.load()

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        card = QFrame()
        card.setProperty("card", True)
        form = QFormLayout(card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(10)

        self.base_url = QLineEdit(settings.base_url)
        self.timeout = QLineEdit(str(settings.timeout))
        self.admin_token = QLineEdit(settings.admin_token)
        self.admin_token.setEchoMode(QLineEdit.Password)
        self.status_lbl = QLabel("جاهز")
        self.status_lbl.setStyleSheet("font-weight:800;")

        form.addRow("API Base URL", self.base_url)
        form.addRow("Timeout (sec)", self.timeout)
        form.addRow("Admin Token", self.admin_token)
        form.addRow("الحالة", self.status_lbl)

        btns = QHBoxLayout()
        self.btn_test = QPushButton("اختبار الاتصال")
        self.btn_save = QPushButton("حفظ الإعدادات")
        btns.addWidget(self.btn_test)
        btns.addWidget(self.btn_save)
        btns.addStretch(1)
        form.addRow(btns)

        hint = QLabel("يرتبط هذا القسم بخدمة HR Mobile API. اليوزر الرسمي للموبايل هو كود الموظف.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#64748b;font-weight:700;")

        root.addWidget(card)
        root.addWidget(hint)
        root.addStretch(1)

        self.btn_test.clicked.connect(self.test_connection)
        self.btn_save.clicked.connect(self.save_settings)
        apply_local_popup_fix(self)

    def _settings(self) -> MobileSettings:
        try:
            timeout = max(1, int(self.timeout.text().strip() or "5"))
        except Exception:
            timeout = 5
        return MobileSettings(
            base_url=self.base_url.text().strip() or "http://127.0.0.1:8000",
            timeout=timeout,
            admin_token=self.admin_token.text().strip(),
        )

    def save_settings(self):
        MobileSettingsStore.save(self._settings())
        self.status_lbl.setText("تم الحفظ ✅")

    def test_connection(self):
        s = self._settings()
        try:
            r = requests.get(f"{s.base_url.rstrip('/')}/health", timeout=s.timeout)
            if r.status_code == 200:
                self.status_lbl.setText("متصل ✅")
            else:
                self.status_lbl.setText(f"فشل ❌ ({r.status_code})")
        except Exception as exc:
            self.status_lbl.setText(f"فشل ❌ ({type(exc).__name__})")


class MobileSyncMonitorTab(QWidget):
    STATE_LABELS = {
        'pending': 'معلقة',
        'synced': 'متزامنة',
        'failed': 'فشلت',
        '': '-',
    }

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = MobileAttendanceService()
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame(); filters.setProperty('card', True)
        fl = QVBoxLayout(filters); fl.setContentsMargins(12,12,12,12); fl.setSpacing(8)
        row1 = QHBoxLayout(); row1.setContentsMargins(0,0,0,0); row1.setSpacing(8)
        row2 = QHBoxLayout(); row2.setContentsMargins(0,0,0,0); row2.setSpacing(8)
        self.search = QLineEdit(); self.search.setPlaceholderText('بحث بالكود أو الاسم أو الفرع أو الخطأ')
        self.state = QComboBox(); self.state.addItems(['الكل','pending','synced','failed'])
        self.btn_refresh = QPushButton('تحديث')
        self.btn_sync = QPushButton('تنفيذ المزامنة')
        self.btn_requeue = QPushButton('إعادة جدولة الفاشل')
        self.btn_open_payload = QPushButton('عرض Payload')
        row1.addWidget(self.search, 2)
        row1.addWidget(self.state, 1)
        row1.addWidget(self.btn_refresh)
        row1.addWidget(self.btn_sync)
        row2.addWidget(self.btn_requeue)
        row2.addWidget(self.btn_open_payload)
        row2.addStretch(1)
        fl.addLayout(row1); fl.addLayout(row2)

        kpis = QFrame(); kpis.setProperty('card', True)
        kl = QHBoxLayout(kpis); kl.setContentsMargins(12,10,12,10); kl.setSpacing(8)
        self.kpi_total = QLabel('الإجمالي: 0')
        self.kpi_pending = QLabel('معلقة: 0')
        self.kpi_synced = QLabel('متزامنة: 0')
        self.kpi_failed = QLabel('فشلت: 0')
        for w in [self.kpi_total, self.kpi_pending, self.kpi_synced, self.kpi_failed]:
            w.setProperty('card', True)
            w.setAlignment(Qt.AlignCenter)
            w.setStyleSheet('padding:8px 12px;font-weight:800;')
            kl.addWidget(w)

        self.table = QTableWidget(0, 10)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalHeaderLabels(['Queue#','Log#','الكود','الاسم','الفرع','الحالة المستهدفة','حالة المزامنة','محاولات','آخر خطأ','وقت الإضافة'])
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(34)

        note = QLabel('مراقبة طابور مزامنة قرارات حضور الموبايل مع إمكانية إعادة جدولة الفاشل وعرض الـ payload.')
        note.setWordWrap(True)
        note.setStyleSheet('color:#64748b;font-weight:700;')

        root.addWidget(filters)
        root.addWidget(kpis)
        root.addWidget(note)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.search.returnPressed.connect(self.load_data)
        self.state.currentIndexChanged.connect(self.load_data)
        self.btn_sync.clicked.connect(self.run_sync)
        self.btn_requeue.clicked.connect(self.requeue_failed)
        self.btn_open_payload.clicked.connect(self.show_selected_payload)
        apply_local_popup_fix(self)
        self.load_data()

    def _selected_queue_ids(self) -> list[int]:
        out = []
        seen = set()
        for idx in self.table.selectionModel().selectedRows():
            item = self.table.item(idx.row(), 0)
            if not item:
                continue
            try:
                qid = int(item.text())
            except Exception:
                continue
            if qid not in seen:
                seen.add(qid)
                out.append(qid)
        return out

    def update_kpis(self):
        s = self.svc.sync_queue_stats()
        self.kpi_total.setText(f"الإجمالي: {s.get('total',0)}")
        self.kpi_pending.setText(f"معلقة: {s.get('pending',0)}")
        self.kpi_synced.setText(f"متزامنة: {s.get('synced',0)}")
        self.kpi_failed.setText(f"فشلت: {s.get('failed',0)}")

    def load_data(self):
        rows = self.svc.list_sync_queue(sync_state=self.state.currentText(), search=self.search.text())
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            vals = [
                str(row['id']), str(row['log_id']), str(row['employee_code'] or ''), str(row['employee_name'] or ''),
                str(row['branch'] or ''), str(row['target_status'] or ''), self.STATE_LABELS.get(str(row['sync_state'] or ''), str(row['sync_state'] or '')),
                str(row['retry_count'] or 0), str(row['last_error'] or ''), str(row['queued_at'] or ''),
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c in (0,1,7):
                    it.setTextAlignment(Qt.AlignCenter)
                if c == 6:
                    st = str(row['sync_state'] or '')
                    if st == 'synced':
                        it.setBackground(QColor('#dcfce7')); it.setForeground(QColor('#166534'))
                    elif st == 'failed':
                        it.setBackground(QColor('#fee2e2')); it.setForeground(QColor('#991b1b'))
                    else:
                        it.setBackground(QColor('#fef3c7')); it.setForeground(QColor('#92400e'))
                self.table.setItem(r, c, it)
        self.update_kpis()

    def run_sync(self):
        synced, failed = self.svc.process_sync_queue()
        QMessageBox.information(self, 'Sync Monitor', f"تمت مزامنة {synced} عنصر" + (f"\nوفشل {failed} عنصر" if failed else ''))
        self.load_data()

    def requeue_failed(self):
        ids = self._selected_queue_ids()
        count = self.svc.requeue_failed(ids if ids else None)
        QMessageBox.information(self, 'Sync Monitor', f'تمت إعادة جدولة {count} عنصر')
        self.load_data()

    def show_selected_payload(self):
        ids = self._selected_queue_ids()
        if not ids:
            QMessageBox.warning(self, 'Sync Monitor', 'اختر صفًا واحدًا أولًا')
            return
        payload = self.svc.queue_row_payload(ids[0])
        dlg = QDialog(self)
        dlg.setWindowTitle('Sync Payload')
        dlg.resize(900, 600)
        lay = QVBoxLayout(dlg)
        view = QTextEdit(dlg)
        view.setReadOnly(True)
        view.setPlainText(payload or '{}')
        lay.addWidget(view)
        dlg.exec()

class MobileAttendanceAuditTab(QWidget):
    STATUS_LABELS = {
        'Pending': 'معلق',
        'Approved': 'معتمد',
        'Rejected': 'مرفوض',
        'Suspicious': 'مشتبه',
        'Auto-Approved': 'اعتماد تلقائي',
        '': '-',
    }

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = MobileAttendanceService()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame()
        filters.setProperty('card', True)
        fl = QVBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)

        row1 = QHBoxLayout(); row1.setContentsMargins(0,0,0,0); row1.setSpacing(8)
        row2 = QHBoxLayout(); row2.setContentsMargins(0,0,0,0); row2.setSpacing(8)

        self.search = QLineEdit(); self.search.setPlaceholderText('بحث بالكود أو الاسم أو الملاحظة')
        self.branch = QComboBox(); self.branch.addItem('الكل')
        for b in self.svc.list_audit_branches():
            self.branch.addItem(b)
        self.status_filter = QComboBox(); self.status_filter.addItems(['الكل', 'Pending', 'Approved', 'Rejected', 'Suspicious', 'Auto-Approved'])
        self.reviewer = QComboBox(); self.reviewer.addItem('الكل')
        for r in self.svc.list_audit_reviewers():
            self.reviewer.addItem(r)
        self.decision_filter = QComboBox(); self.decision_filter.addItems(['الكل', 'manual', 'manual_single', 'smart_engine', 'smart_engine_single', 'conditional_approve'])
        self.date_from = QDateEdit(); self.date_from.setCalendarPopup(True); self.date_from.setDisplayFormat('yyyy-MM-dd'); self.date_from.setDate(datetime.now().date() - timedelta(days=30))
        self.date_to = QDateEdit(); self.date_to.setCalendarPopup(True); self.date_to.setDisplayFormat('yyyy-MM-dd'); self.date_to.setDate(datetime.now().date())
        self.btn_refresh = QPushButton('تحديث')

        row1.addWidget(self.search, 2)
        row1.addWidget(self.branch, 1)
        row1.addWidget(self.status_filter, 1)
        row1.addWidget(self.reviewer, 1)
        row1.addWidget(self.btn_refresh)

        row2.addWidget(QLabel('من'))
        row2.addWidget(self.date_from)
        row2.addWidget(QLabel('إلى'))
        row2.addWidget(self.date_to)
        row2.addWidget(self.decision_filter, 1)
        row2.addStretch(1)

        fl.addLayout(row1)
        fl.addLayout(row2)

        kpis = QFrame(); kpis.setProperty('card', True)
        kl = QHBoxLayout(kpis); kl.setContentsMargins(12,10,12,10); kl.setSpacing(8)
        self.kpi_total = QLabel('إجمالي السجل: 0')
        self.kpi_manual = QLabel('يدوي: 0')
        self.kpi_smart = QLabel('ذكي: 0')
        self.kpi_conditional = QLabel('مشروط: 0')
        for w in [self.kpi_total, self.kpi_manual, self.kpi_smart, self.kpi_conditional]:
            w.setStyleSheet('font-weight:900;color:#0f172a;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px 12px;')
            kl.addWidget(w)
        kl.addStretch(1)

        self.table = QTableWidget(0, 10)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setHorizontalHeaderLabels(['الكود','الاسم','الفرع','من حالة','إلى حالة','المراجع','وقت القرار','المصدر','الملاحظة','العلامات'])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)

        note = QLabel('عرض قراءة فقط لسجل مراجعات حضور الموبايل مع فلترة مرنة حسب الفترة والمراجع والحالة.')
        note.setStyleSheet('color:#64748b;font-weight:700;')

        root.addWidget(filters)
        root.addWidget(kpis)
        root.addWidget(note)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.search.returnPressed.connect(self.load_data)
        self.branch.currentIndexChanged.connect(self.load_data)
        self.status_filter.currentIndexChanged.connect(self.load_data)
        self.reviewer.currentIndexChanged.connect(self.load_data)
        self.decision_filter.currentIndexChanged.connect(self.load_data)
        self.date_from.dateChanged.connect(lambda *_: self.load_data())
        self.date_to.dateChanged.connect(lambda *_: self.load_data())

        self.load_data()
        apply_local_popup_fix(self)

    def _label_status(self, status: str) -> str:
        return self.STATUS_LABELS.get(str(status or '').strip(), str(status or '-'))

    def load_data(self):
        rows = self.svc.list_review_audit(
            search=self.search.text(),
            branch=self.branch.currentText(),
            status_filter=self.status_filter.currentText(),
            reviewer=self.reviewer.currentText(),
            decision_filter=self.decision_filter.currentText(),
            date_from=self.date_from.date().toString('yyyy-MM-dd'),
            date_to=self.date_to.date().toString('yyyy-MM-dd'),
        )
        self.table.setRowCount(len(rows))
        manual_count = 0
        smart_count = 0
        conditional_count = 0
        for i, r in enumerate(rows):
            ds = str(r['decision_source'] or '')
            if ds.startswith('manual'):
                manual_count += 1
            elif ds.startswith('smart_engine'):
                smart_count += 1
            elif ds == 'conditional_approve':
                conditional_count += 1
            vals = [
                r['employee_code'] or '-',
                r['employee_name'] or '-',
                r['branch'] or '-',
                self._label_status(r['previous_status']),
                self._label_status(r['new_status']),
                r['reviewed_by'] or '-',
                r['reviewed_at'] or '-',
                ds or '-',
                r['review_note'] or '-',
                r['review_flags'] or '-',
            ]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if j == 0:
                    item.setData(Qt.UserRole, dict(r))
                if j in (3,4):
                    raw_status = str(r['previous_status'] if j == 3 else r['new_status'] or '').strip()
                    norm_map = {'معتمد': 'Approved', 'اعتماد تلقائي': 'Auto-Approved', 'مرفوض': 'Rejected', 'مشتبه': 'Suspicious', 'معلق': 'Pending'}
                    _style_status_item(item, _status_visuals(norm_map.get(str(v).strip(), raw_status)))
                self.table.setItem(i, j, item)
        self.kpi_total.setText(f'إجمالي السجل: {len(rows)}')
        self.kpi_manual.setText(f'يدوي: {manual_count}')
        self.kpi_smart.setText(f'ذكي: {smart_count}')
        self.kpi_conditional.setText(f'مشروط: {conditional_count}')
        if rows:
            self.table.selectRow(0)




class MobileDeviceService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")
        self._ensure_table()

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _ensure_table(self) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute(
                """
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
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_devices_emp_id ON employee_mobile_devices(employee_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_devices_code ON employee_mobile_devices(employee_code)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_devices_enabled ON employee_mobile_devices(is_enabled)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_mobile_devices_token_status ON employee_mobile_devices(token_status)")
            con.commit()
        finally:
            con.close()

    def list_branches(self) -> list[str]:
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(branch,'') AS branch FROM employees ORDER BY branch").fetchall()
            return [str(r[0]) for r in rows if str(r[0]).strip()]
        finally:
            con.close()

    def list_devices(self, *, search: str = '', branch: str = 'الكل', platform: str = 'الكل', enabled_filter: str = 'الكل', token_filter: str = 'الكل'):
        con = self._connect()
        try:
            sql = """
            SELECT
                d.id,
                d.employee_id,
                d.employee_code,
                COALESCE(e.name,'') AS employee_name,
                COALESCE(e.branch,'') AS branch,
                d.device_id,
                COALESCE(d.device_name,'') AS device_name,
                COALESCE(d.platform,'') AS platform,
                COALESCE(d.app_version,'') AS app_version,
                COALESCE(d.fcm_token,'') AS fcm_token,
                COALESCE(d.token_status,'missing') AS token_status,
                COALESCE(d.last_active_at,'') AS last_active_at,
                COALESCE(d.is_enabled,1) AS is_enabled,
                COALESCE(d.is_primary,0) AS is_primary,
                COALESCE(d.notes,'') AS notes
            FROM employee_mobile_devices d
            LEFT JOIN employees e ON e.id = d.employee_id
            WHERE 1=1
            """
            params=[]
            s=(search or '').strip()
            if s:
                q=f"%{s}%"
                sql += " AND (d.employee_code LIKE ? OR COALESCE(e.name,'') LIKE ? OR d.device_id LIKE ? OR COALESCE(d.device_name,'') LIKE ?)"
                params.extend([q,q,q,q])
            if branch and branch != 'الكل':
                sql += " AND COALESCE(e.branch,'') = ?"
                params.append(branch)
            if platform and platform != 'الكل':
                sql += " AND COALESCE(d.platform,'') = ?"
                params.append(platform)
            if enabled_filter == 'مفعل فقط':
                sql += " AND COALESCE(d.is_enabled,1) = 1"
            elif enabled_filter == 'معطل فقط':
                sql += " AND COALESCE(d.is_enabled,1) = 0"
            if token_filter == 'مع توكن فقط':
                sql += " AND TRIM(COALESCE(d.fcm_token,'')) <> ''"
            elif token_filter == 'بدون توكن':
                sql += " AND TRIM(COALESCE(d.fcm_token,'')) = ''"
            sql += " ORDER BY COALESCE(e.branch,''), d.employee_code, d.id DESC"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def _resolve_employee(self, con, employee_code: str):
        code = (employee_code or '').strip()
        row = con.execute("SELECT id, code FROM employees WHERE code=?", (code,)).fetchone()
        if not row:
            raise ValueError('كود الموظف غير موجود في جدول الموظفين')
        return int(row['id']), str(row['code'])

    def save_device(self, payload: dict) -> int:
        con = self._connect()
        try:
            cur = con.cursor()
            employee_id, employee_code = self._resolve_employee(con, payload.get('employee_code', ''))
            device_id = str(payload.get('device_id') or '').strip()
            if not device_id:
                raise ValueError('رقم الجهاز Device ID مطلوب')
            device_name = str(payload.get('device_name') or '').strip()
            platform = str(payload.get('platform') or '').strip()
            app_version = str(payload.get('app_version') or '').strip()
            fcm_token = str(payload.get('fcm_token') or '').strip()
            token_status = str(payload.get('token_status') or ('active' if fcm_token else 'missing')).strip() or 'missing'
            last_active_at = str(payload.get('last_active_at') or '').strip()
            is_enabled = 1 if payload.get('is_enabled', True) else 0
            is_primary = 1 if payload.get('is_primary', False) else 0
            notes = str(payload.get('notes') or '').strip()
            row_id = int(payload.get('id') or 0)
            if is_primary:
                cur.execute("UPDATE employee_mobile_devices SET is_primary=0, updated_at=CURRENT_TIMESTAMP WHERE employee_id=?", (employee_id,))
            if row_id:
                cur.execute(
                    """
                    UPDATE employee_mobile_devices
                    SET employee_id=?, employee_code=?, device_id=?, device_name=?, platform=?, app_version=?,
                        fcm_token=?, token_status=?, last_active_at=?, is_enabled=?, is_primary=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                    """,
                    (employee_id, employee_code, device_id, device_name, platform, app_version, fcm_token, token_status,
                     last_active_at, is_enabled, is_primary, notes, row_id)
                )
                if cur.rowcount == 0:
                    raise ValueError('السجل المطلوب تعديله غير موجود')
                saved_id = row_id
            else:
                cur.execute(
                    """
                    INSERT INTO employee_mobile_devices (
                        employee_id, employee_code, device_id, device_name, platform, app_version,
                        fcm_token, token_status, last_active_at, is_enabled, is_primary, notes
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (employee_id, employee_code, device_id, device_name, platform, app_version,
                     fcm_token, token_status, last_active_at, is_enabled, is_primary, notes)
                )
                saved_id = int(cur.lastrowid)
            con.commit()
            return saved_id
        except sqlite3.IntegrityError as e:
            raise ValueError('هذا Device ID مسجل بالفعل على جهاز آخر') from e
        finally:
            con.close()

    def toggle_devices(self, ids: list[int], enabled: bool) -> None:
        if not ids:
            return
        con = self._connect()
        try:
            qmarks = ','.join('?' for _ in ids)
            con.execute(f"UPDATE employee_mobile_devices SET is_enabled=?, updated_at=CURRENT_TIMESTAMP WHERE id IN ({qmarks})", [1 if enabled else 0, *ids])
            con.commit()
        finally:
            con.close()

    def clear_tokens(self, ids: list[int]) -> None:
        if not ids:
            return
        con = self._connect()
        try:
            qmarks = ','.join('?' for _ in ids)
            con.execute(f"UPDATE employee_mobile_devices SET fcm_token='', token_status='missing', updated_at=CURRENT_TIMESTAMP WHERE id IN ({qmarks})", ids)
            con.commit()
        finally:
            con.close()

    def set_primary(self, row_id: int) -> None:
        con = self._connect()
        try:
            row = con.execute("SELECT employee_id FROM employee_mobile_devices WHERE id=?", (row_id,)).fetchone()
            if not row:
                raise ValueError('الجهاز غير موجود')
            emp_id = int(row['employee_id'])
            con.execute("UPDATE employee_mobile_devices SET is_primary=0, updated_at=CURRENT_TIMESTAMP WHERE employee_id=?", (emp_id,))
            con.execute("UPDATE employee_mobile_devices SET is_primary=1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (row_id,))
            con.commit()
        finally:
            con.close()


class MobileDeviceDialog(QDialog):
    def __init__(self, svc: MobileDeviceService, row_data: dict | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = svc
        self.row_data = row_data or {}
        self.setWindowTitle('بيانات الجهاز')
        self.resize(560, 460)
        root = QVBoxLayout(self)
        form = QFormLayout()
        form.setContentsMargins(10, 10, 10, 10)
        form.setSpacing(8)

        self.employee_code = QLineEdit(str(self.row_data.get('employee_code') or ''))
        self.device_id = QLineEdit(str(self.row_data.get('device_id') or ''))
        self.device_name = QLineEdit(str(self.row_data.get('device_name') or ''))
        self.platform = QComboBox(); self.platform.addItems(['', 'Android', 'iOS'])
        self.platform.setCurrentText(str(self.row_data.get('platform') or 'Android'))
        self.app_version = QLineEdit(str(self.row_data.get('app_version') or ''))
        self.fcm_token = QTextEdit(); self.fcm_token.setMaximumHeight(80); self.fcm_token.setPlainText(str(self.row_data.get('fcm_token') or ''))
        self.token_status = QComboBox(); self.token_status.addItems(['missing', 'active', 'expired', 'revoked'])
        self.token_status.setCurrentText(str(self.row_data.get('token_status') or ('active' if self.row_data.get('fcm_token') else 'missing')))
        self.last_active_at = QLineEdit(str(self.row_data.get('last_active_at') or datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        self.is_enabled = QComboBox(); self.is_enabled.addItems(['مفعل', 'معطل'])
        self.is_enabled.setCurrentIndex(0 if int(self.row_data.get('is_enabled', 1) or 0) == 1 else 1)
        self.is_primary = QComboBox(); self.is_primary.addItems(['لا', 'نعم'])
        self.is_primary.setCurrentIndex(1 if int(self.row_data.get('is_primary', 0) or 0) == 1 else 0)
        self.notes = QTextEdit(); self.notes.setMaximumHeight(80); self.notes.setPlainText(str(self.row_data.get('notes') or ''))

        form.addRow('كود الموظف', self.employee_code)
        form.addRow('Device ID', self.device_id)
        form.addRow('اسم الجهاز', self.device_name)
        form.addRow('المنصة', self.platform)
        form.addRow('إصدار التطبيق', self.app_version)
        form.addRow('FCM Token', self.fcm_token)
        form.addRow('حالة التوكن', self.token_status)
        form.addRow('آخر نشاط', self.last_active_at)
        form.addRow('الحالة', self.is_enabled)
        form.addRow('الجهاز الرئيسي', self.is_primary)
        form.addRow('ملاحظات', self.notes)
        root.addLayout(form)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.btn_save = QPushButton('حفظ')
        self.btn_cancel = QPushButton('إلغاء')
        actions.addWidget(self.btn_save)
        actions.addWidget(self.btn_cancel)
        root.addLayout(actions)
        self.btn_save.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        apply_local_popup_fix(self)

    def payload(self) -> dict:
        data = dict(self.row_data)
        data.update({
            'employee_code': self.employee_code.text().strip(),
            'device_id': self.device_id.text().strip(),
            'device_name': self.device_name.text().strip(),
            'platform': self.platform.currentText().strip(),
            'app_version': self.app_version.text().strip(),
            'fcm_token': self.fcm_token.toPlainText().strip(),
            'token_status': self.token_status.currentText().strip(),
            'last_active_at': self.last_active_at.text().strip(),
            'is_enabled': self.is_enabled.currentIndex() == 0,
            'is_primary': self.is_primary.currentIndex() == 1,
            'notes': self.notes.toPlainText().strip(),
        })
        return data


class MobileDevicesTab(QWidget):
    TOKEN_LABELS = {'missing': 'بدون توكن', 'active': 'نشط', 'expired': 'منتهي', 'revoked': 'ملغي'}
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = MobileDeviceService()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame(); filters.setProperty('card', True)
        fl = QHBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)
        self.search = QLineEdit(); self.search.setPlaceholderText('بحث بالكود / الاسم / Device ID / اسم الجهاز')
        self.branch = QComboBox(); self.branch.addItem('الكل'); [self.branch.addItem(b) for b in self.svc.list_branches()]
        self.platform = QComboBox(); self.platform.addItems(['الكل', 'Android', 'iOS'])
        self.enabled_filter = QComboBox(); self.enabled_filter.addItems(['الكل', 'مفعل فقط', 'معطل فقط'])
        self.token_filter = QComboBox(); self.token_filter.addItems(['الكل', 'مع توكن فقط', 'بدون توكن'])
        self.btn_refresh = QPushButton('تحديث')
        self.btn_add = QPushButton('إضافة/ربط جهاز')
        self.btn_edit = QPushButton('تعديل')
        self.btn_enable = QPushButton('تفعيل')
        self.btn_disable = QPushButton('تعطيل')
        self.btn_clear_token = QPushButton('مسح التوكن')
        self.btn_primary = QPushButton('جعله رئيسي')
        for w, stretch in [(self.search,2),(self.branch,1),(self.platform,1),(self.enabled_filter,1),(self.token_filter,1)]:
            fl.addWidget(w, stretch)
        for b in [self.btn_refresh, self.btn_add, self.btn_edit, self.btn_enable, self.btn_disable, self.btn_clear_token, self.btn_primary]:
            fl.addWidget(b)

        kpi = QFrame(); kpi.setProperty('card', True)
        kl = QHBoxLayout(kpi); kl.setContentsMargins(12,10,12,10); kl.setSpacing(10)
        self.kpi_total = QLabel('إجمالي الأجهزة: 0')
        self.kpi_active = QLabel('المفعلة: 0')
        self.kpi_disabled = QLabel('المعطلة: 0')
        self.kpi_tokens = QLabel('مع توكن: 0')
        self.kpi_primary = QLabel('رئيسي: 0')
        for lab in [self.kpi_total, self.kpi_active, self.kpi_disabled, self.kpi_tokens, self.kpi_primary]:
            lab.setProperty('kpiPill', True)
            kl.addWidget(lab)
        kl.addStretch(1)

        note = QLabel('هذه المرحلة تجهز إدارة الأجهزة والتوكنات من الديسكتوب، وتجعل ربط الموبايل الخارجي لاحقًا أكثر أمانًا وسيطرة.')
        note.setStyleSheet('color:#64748b;font-weight:700;')

        self.table = QTableWidget(0, 11)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalHeaderLabels(['الكود','الاسم','الفرع','Device ID','اسم الجهاز','المنصة','الإصدار','التوكن','آخر نشاط','الحالة','رئيسي'])
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)

        root.addWidget(filters)
        root.addWidget(kpi)
        root.addWidget(note)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.search.returnPressed.connect(self.load_data)
        self.branch.currentIndexChanged.connect(self.load_data)
        self.platform.currentIndexChanged.connect(self.load_data)
        self.enabled_filter.currentIndexChanged.connect(self.load_data)
        self.token_filter.currentIndexChanged.connect(self.load_data)
        self.btn_add.clicked.connect(self.add_device)
        self.btn_edit.clicked.connect(self.edit_current)
        self.btn_enable.clicked.connect(lambda: self.toggle_selected(True))
        self.btn_disable.clicked.connect(lambda: self.toggle_selected(False))
        self.btn_clear_token.clicked.connect(self.clear_selected_tokens)
        self.btn_primary.clicked.connect(self.make_primary)

        self.load_data()
        apply_local_popup_fix(self)

    def _selected_ids(self) -> list[int]:
        ids=[]
        for idx in self.table.selectionModel().selectedRows():
            item=self.table.item(idx.row(),0)
            if item is not None:
                data=item.data(Qt.UserRole) or {}
                try: ids.append(int(data.get('id')))
                except Exception: pass
        return ids

    def _current_row_data(self):
        row=self.table.currentRow()
        if row<0: return None
        item=self.table.item(row,0)
        return item.data(Qt.UserRole) if item else None

    def _style_bool(self, item: QTableWidgetItem, enabled: bool, true_label: str, false_label: str):
        item.setText(true_label if enabled else false_label)
        if enabled:
            item.setBackground(QColor('#dcfce7')); item.setForeground(QColor('#166534'))
        else:
            item.setBackground(QColor('#fee2e2')); item.setForeground(QColor('#b91c1c'))
        item.setTextAlignment(Qt.AlignCenter)

    def load_data(self):
        rows = self.svc.list_devices(
            search=self.search.text(),
            branch=self.branch.currentText(),
            platform=self.platform.currentText(),
            enabled_filter=self.enabled_filter.currentText(),
            token_filter=self.token_filter.currentText(),
        )
        self.table.setRowCount(len(rows))
        total=active=disabled=tokens=primary=0
        for i,r in enumerate(rows):
            total += 1
            active += 1 if int(r['is_enabled'] or 0) == 1 else 0
            disabled += 1 if int(r['is_enabled'] or 0) == 0 else 0
            tokens += 1 if str(r['fcm_token'] or '').strip() else 0
            primary += 1 if int(r['is_primary'] or 0) == 1 else 0
            vals=[r['employee_code'], r['employee_name'] or '-', r['branch'] or '-', r['device_id'], r['device_name'] or '-', r['platform'] or '-', r['app_version'] or '-', self.TOKEN_LABELS.get(str(r['token_status'] or '').strip(), str(r['token_status'] or '-') or '-'), r['last_active_at'] or '-', '', '']
            for j,v in enumerate(vals):
                item=QTableWidgetItem(str(v))
                if j==0:
                    item.setData(Qt.UserRole, dict(r))
                self.table.setItem(i,j,item)
            self._style_bool(self.table.item(i,9), int(r['is_enabled'] or 0)==1, 'مفعل', 'معطل')
            self._style_bool(self.table.item(i,10), int(r['is_primary'] or 0)==1, 'نعم', 'لا')
            token_item=self.table.item(i,7)
            if str(r['fcm_token'] or '').strip():
                token_item.setBackground(QColor('#dbeafe')); token_item.setForeground(QColor('#1d4ed8'))
            else:
                token_item.setBackground(QColor('#f1f5f9')); token_item.setForeground(QColor('#475569'))
            token_item.setTextAlignment(Qt.AlignCenter)
        self.kpi_total.setText(f'إجمالي الأجهزة: {total}')
        self.kpi_active.setText(f'المفعلة: {active}')
        self.kpi_disabled.setText(f'المعطلة: {disabled}')
        self.kpi_tokens.setText(f'مع توكن: {tokens}')
        self.kpi_primary.setText(f'رئيسي: {primary}')
        if rows:
            self.table.selectRow(0)

    def add_device(self):
        dlg = MobileDeviceDialog(self.svc, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            self.svc.save_device(dlg.payload())
            QMessageBox.information(self, 'تم', 'تم حفظ بيانات الجهاز بنجاح.')
            self.load_data()
        except Exception as e:
            QMessageBox.warning(self, 'تعذر الحفظ', str(e))

    def edit_current(self):
        data = self._current_row_data()
        if not data:
            QMessageBox.information(self, 'تنبيه', 'اختر جهازًا أولاً.')
            return
        dlg = MobileDeviceDialog(self.svc, row_data=dict(data), parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            self.svc.save_device(dlg.payload())
            QMessageBox.information(self, 'تم', 'تم تحديث بيانات الجهاز بنجاح.')
            self.load_data()
        except Exception as e:
            QMessageBox.warning(self, 'تعذر الحفظ', str(e))

    def toggle_selected(self, enabled: bool):
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, 'تنبيه', 'اختر جهازًا واحدًا على الأقل.')
            return
        self.svc.toggle_devices(ids, enabled)
        self.load_data()

    def clear_selected_tokens(self):
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, 'تنبيه', 'اختر جهازًا واحدًا على الأقل.')
            return
        self.svc.clear_tokens(ids)
        self.load_data()

    def make_primary(self):
        data = self._current_row_data()
        if not data:
            QMessageBox.information(self, 'تنبيه', 'اختر جهازًا واحدًا أولاً.')
            return
        try:
            self.svc.set_primary(int(data['id']))
            self.load_data()
        except Exception as e:
            QMessageBox.warning(self, 'تعذر التنفيذ', str(e))

class MobileAccountsTab(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = MobileAccountService()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame()
        filters.setProperty("card", True)
        fl = QHBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث بالكود أو الاسم")
        self.branch = QComboBox()
        self.branch.addItem("الكل")
        for b in self.svc.list_branches():
            self.branch.addItem(b)
        self.enabled_filter = QComboBox()
        self.enabled_filter.addItems(["الكل", "مفعل فقط", "غير مفعل فقط"])
        self.btn_refresh = QPushButton("تحديث")
        self.btn_create = QPushButton("إنشاء حساب")
        self.btn_enable = QPushButton("تفعيل")
        self.btn_disable = QPushButton("تعطيل")
        self.btn_reset = QPushButton("Reset Password")
        self.btn_force = QPushButton("فرض تغيير كلمة المرور")

        fl.addWidget(self.search, 2)
        fl.addWidget(self.branch, 1)
        fl.addWidget(self.enabled_filter, 1)
        fl.addWidget(self.btn_refresh)
        fl.addWidget(self.btn_create)
        fl.addWidget(self.btn_enable)
        fl.addWidget(self.btn_disable)
        fl.addWidget(self.btn_reset)
        fl.addWidget(self.btn_force)

        self.table = QTableWidget(0, 9)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setHorizontalHeaderLabels([
            "الكود", "الاسم", "الفرع", "الوظيفة", "موبايل مفعل", "الحساب نشط",
            "تغيير كلمة المرور", "آخر دخول", "الحالة"
        ])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)

        note = QLabel("اليوزر الرسمي لدخول الموظف على الموبايل هو كود الموظف نفسه.")
        note.setStyleSheet("color:#64748b;font-weight:700;")

        root.addWidget(filters)
        root.addWidget(note)
        root.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.load_data)
        self.search.returnPressed.connect(self.load_data)
        self.branch.currentIndexChanged.connect(self.load_data)
        self.enabled_filter.currentIndexChanged.connect(self.load_data)
        self.btn_create.clicked.connect(self.create_account)
        self.btn_enable.clicked.connect(lambda: self.toggle_selected(True))
        self.btn_disable.clicked.connect(lambda: self.toggle_selected(False))
        self.btn_reset.clicked.connect(self.reset_selected_password)
        self.btn_force.clicked.connect(self.force_selected_password_change)

        self.load_data()
        apply_local_popup_fix(self)

    def _current_row_data(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        data = self.table.item(row, 0).data(Qt.UserRole)
        return data

    def on_selection_changed(self):
        self.refresh_details()
        self.update_selection_kpi()
        self._refresh_map_hint()

    def update_selection_kpi(self):
        self.kpi_selected.setText(f"المحدد: {len(self._selected_rows_data())}")

    def _parse_selected_coordinates(self):
        data = self._current_row_data()
        if not data:
            return None, None, None
        try:
            lat = float(data.get('latitude'))
            lng = float(data.get('longitude'))
            return lat, lng, data
        except Exception:
            return None, None, data

    def _map_url(self, lat: float, lng: float) -> str:
        return f"https://www.google.com/maps?q={lat},{lng}&z=16"

    def _set_map_html_fallback(self, lat: float | None, lng: float | None, status_text: str = ''):
        if lat is None or lng is None:
            self.map_view.setHtml('<div style="font-weight:700;color:#64748b;">لا توجد إحداثيات صالحة لهذا السجل.</div>')
            return
        url = self._map_url(lat, lng)
        self.map_view.setHtml(
            f"""
            <div style='font-family:Segoe UI,Tahoma; color:#0f172a;'>
              <div style='font-size:16px;font-weight:800;margin-bottom:8px;'>معاينة الموقع المحدد</div>
              <div style='margin-bottom:6px;'>Lat: <b>{lat:.6f}</b> | Lng: <b>{lng:.6f}</b></div>
              <div style='margin-bottom:10px;'>الحالة الحالية: <b>{status_text or '-'}</b></div>
              <div style='padding:14px;border:1px dashed #cbd5e1;border-radius:10px;background:#ffffff;'>
                لم يتم تحميل عنصر خريطة داخلي في هذه البيئة.
                <a href='{url}'>اضغط هنا لفتح الموقع في Google Maps</a>
              </div>
            </div>
            """
        )

    def show_selected_map_preview(self):
        lat, lng, data = self._parse_selected_coordinates()
        status_text = self.STATUS_LABELS.get((data or {}).get('status'), (data or {}).get('status') or '') if data else ''
        if lat is None or lng is None:
            QMessageBox.information(self, 'معاينة الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة لعرضها على الخريطة')
            self._set_map_html_fallback(None, None, status_text)
            return
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            if self._map_web_view is None:
                self._map_web_view = QWebEngineView(self.map_card)
                self._map_web_view.setMinimumHeight(220)
                self.map_card.layout().replaceWidget(self.map_view, self._map_web_view)
                self.map_view.hide()
            self._map_web_view.show()
            self._map_web_view.setUrl(self._map_url(lat, lng))
        except Exception:
            self._set_map_html_fallback(lat, lng, status_text)
            self.map_view.show()
            if self._map_web_view is not None:
                self._map_web_view.hide()

    def open_selected_map_in_browser(self):
        lat, lng, data = self._parse_selected_coordinates()
        if lat is None or lng is None:
            QMessageBox.information(self, 'فتح الموقع', 'هذا السجل لا يحتوي على إحداثيات صالحة')
            return
        webbrowser.open(self._map_url(lat, lng))

    def _refresh_map_hint(self):
        lat, lng, data = self._parse_selected_coordinates()
        if not data:
            self.map_hint.setText('اختر سجلًا يحتوي على إحداثيات صحيحة ثم استخدم المعاينة أو افتح الموقع في المتصفح')
            return
        action_label = self.ACTION_LABELS.get(data.get('action_type'), data.get('action_type') or '-')
        if lat is None or lng is None:
            self.map_hint.setText(f"السجل المحدد لا يحتوي على موقع صالح. الموظف: {data.get('employee_name') or '-'} | العملية: {action_label}")
        else:
            self.map_hint.setText(f"الموظف: {data.get('employee_name') or '-'} | العملية: {action_label} | Lat: {lat:.6f} | Lng: {lng:.6f}")

    def open_table_fullscreen(self):
        dlg = QDialog(self)
        dlg.setWindowTitle('حضور الموبايل — الجدول كامل')
        dlg.resize(1500, 800)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        full_table = QTableWidget(self.table.rowCount(), self.table.columnCount(), dlg)
        full_table.setHorizontalHeaderLabels([self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())])
        full_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        full_table.verticalHeader().setDefaultSectionSize(38)
        full_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        full_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        full_table.setStyleSheet(self.table.styleSheet())
        for r in range(self.table.rowCount()):
            for c in range(self.table.columnCount()):
                src_item = self.table.item(r, c)
                if src_item is not None:
                    clone = src_item.clone()
                    full_table.setItem(r, c, clone)
                cellw = self.table.cellWidget(r, c)
                if isinstance(cellw, QLabel):
                    txt = cellw.text()
                    style = cellw.styleSheet()
                    full_table.setCellWidget(r, c, _make_status_badge(txt, {'bg':'#ffffff','fg':'#0f172a','border':'#cbd5e1'}, full_table))
                    full_table.cellWidget(r, c).setStyleSheet(style)
        lay.addWidget(full_table)
        dlg.exec()

    def show_row_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        if row < 0:
            return
        self.table.setCurrentCell(row, 0)
        self.table.selectRow(row)
        menu = QMenu(self)
        act_approve = menu.addAction('اعتماد المحدد')
        act_flag = menu.addAction('تعليم المحدد مشتبه')
        act_reject = menu.addAction('رفض المحدد')
        act_smart = menu.addAction('فحص ذكي للمحدد')
        act_pending = menu.addAction('إرجاع المحدد إلى معلق')
        _apply_light_popup_style(menu)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_approve:
            self.set_current_status('Approved')
        elif chosen == act_flag:
            self.set_current_status('Suspicious')
        elif chosen == act_reject:
            self.set_current_status('Rejected')
        elif chosen == act_smart:
            self.apply_smart_review_to_current()
        elif chosen == act_pending:
            self.set_current_status('Pending')

    def update_kpis(self, rows):
        rows_list = [dict(r) for r in rows]
        total = len(rows_list)
        def _count(status_name: str) -> int:
            return sum(1 for r in rows_list if self.svc.normalize_status(r.get('status') or '') == status_name)
        self.kpi_total.setText(f"إجمالي الحركات: {total}")
        self.kpi_pending.setText(f"معلق: {_count('Pending')}")
        self.kpi_approved.setText(f"معتمد: {_count('Approved') + _count('Auto-Approved')}")
        self.kpi_suspicious.setText(f"مشتبه: {_count('Suspicious')}")
        self.kpi_rejected.setText(f"مرفوض: {_count('Rejected')}")
        self.update_selection_kpi()

    def select_all_rows(self):
        self.table.selectAll()
        self.update_selection_kpi()

    def clear_selection(self):
        self.table.clearSelection()
        self.update_selection_kpi()

    def select_rows_by_status_pending(self):
        self.table.clearSelection()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 9)
            if item and item.text().strip() == 'معلق':
                self.table.selectRow(row)
        self.update_selection_kpi()

    def _confirm_bulk_action(self, action_title: str, count: int) -> bool:
        if count <= 0:
            QMessageBox.warning(self, 'حضور الموبايل', 'حدد صفًا واحدًا على الأقل')
            return False
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle('تأكيد العملية')
        msg.setText(f'سيتم تنفيذ: {action_title}')
        msg.setInformativeText(f'عدد الحركات المحددة: {count}')
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.button(QMessageBox.Yes).setText('تأكيد')
        msg.button(QMessageBox.No).setText('إلغاء')
        return msg.exec() == QMessageBox.Yes

    def load_data(self):
        rows = self.svc.list_accounts(
            search=self.search.text(),
            branch=self.branch.currentText(),
            enabled_filter=self.enabled_filter.currentText(),
        )
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            state_txt = "له حساب" if r["account_id"] else "بدون حساب"
            vals = [
                r["employee_code"],
                r["employee_name"],
                r["branch"],
                r["job_title"],
                "نعم" if int(r["mobile_enabled"] or 0) else "لا",
                "نعم" if int(r["account_active"] or 0) else "لا",
                "مطلوب" if int(r["must_change_password"] or 0) else "لا",
                r["last_login_at"] or "-",
                state_txt,
            ]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if j == 0:
                    item.setData(Qt.UserRole, dict(r))
                self.table.setItem(i, j, item)
        if rows:
            self.table.selectRow(0)

    def create_account(self):
        data = self._current_row_data()
        if not data:
            QMessageBox.warning(self, "حسابات الموبايل", "اختر موظفًا أولًا")
            return
        if data.get("account_id"):
            QMessageBox.information(self, "حسابات الموبايل", "هذا الموظف لديه حساب بالفعل")
            return
        try:
            password = self.svc.create_account(int(data["employee_id"]), str(data["employee_code"]))
            QMessageBox.information(
                self,
                "تم إنشاء الحساب",
                f"تم إنشاء حساب موبايل بنجاح.\n\nاليوزر: {data['employee_code']}\nالباسورد المؤقت: {password}\n\nسيُطلب من الموظف تغييرها عند أول دخول.",
            )
            self.load_data()
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", str(exc))

    def toggle_selected(self, enabled: bool):
        data = self._current_row_data()
        if not data or not data.get("account_id"):
            QMessageBox.warning(self, "حسابات الموبايل", "اختر موظفًا لديه حساب أولًا")
            return
        self.svc.set_enabled(str(data["employee_code"]), enabled)
        self.load_data()

    def reset_selected_password(self):
        data = self._current_row_data()
        if not data or not data.get("account_id"):
            QMessageBox.warning(self, "حسابات الموبايل", "اختر موظفًا لديه حساب أولًا")
            return
        password = self.svc.reset_password(str(data["employee_code"]))
        try:
            QApplication.clipboard().setText(password)
        except Exception:
            pass
        QMessageBox.information(
            self,
            "Reset Password",
            f"تمت إعادة تعيين كلمة المرور.\n\nاليوزر: {data['employee_code']}\nالباسورد المؤقت: {password}\n\nتم نسخ الباسورد تلقائيًا إلى الحافظة.",
        )
        self.load_data()

    def force_selected_password_change(self):
        data = self._current_row_data()
        if not data or not data.get("account_id"):
            QMessageBox.warning(self, "حسابات الموبايل", "اختر موظفًا لديه حساب أولًا")
            return
        self.svc.force_password_change(str(data["employee_code"]), True)
        QMessageBox.information(self, "حسابات الموبايل", "تم تفعيل إجبار تغيير كلمة المرور")
        self.load_data()




class MobilePayslipService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def list_branches(self) -> list[str]:
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(branch,'') AS branch FROM employees ORDER BY branch").fetchall()
            return [str(r[0]) for r in rows if str(r[0]).strip()]
        finally:
            con.close()

    def list_employees(self, branch: str = "الكل", search: str = ""):
        con = self._connect()
        try:
            sql = "SELECT id, COALESCE(code,'') AS code, COALESCE(name,'') AS name, COALESCE(branch,'') AS branch, COALESCE(job_title,'') AS job_title FROM employees WHERE 1=1"
            params = []
            if branch and branch != "الكل":
                sql += " AND COALESCE(branch,'') = ?"
                params.append(branch)
            if search.strip():
                q = f"%{search.strip()}%"
                sql += " AND (COALESCE(code,'') LIKE ? OR COALESCE(name,'') LIKE ?)"
                params.extend([q, q])
            sql += " ORDER BY code"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def list_months(self) -> list[str]:
        con = self._connect()
        try:
            months: list[str] = []
            seen = set()
            for sql in [
                "SELECT DISTINCT month AS m FROM payroll_runs WHERE COALESCE(month,'') <> '' ORDER BY month DESC",
                "SELECT DISTINCT substr(COALESCE(created_month,''),1,7) AS m FROM carried_loans WHERE COALESCE(created_month,'') <> '' ORDER BY m DESC",
                "SELECT DISTINCT substr(COALESCE(day,''),1,7) AS m FROM advances WHERE COALESCE(day,'') <> '' ORDER BY m DESC",
            ]:
                try:
                    rows = con.execute(sql).fetchall()
                except Exception:
                    rows = []
                for r in rows:
                    m = str(r[0] or '').strip()
                    if len(m) == 7 and m not in seen:
                        seen.add(m)
                        months.append(m)
            months.sort(reverse=True)
            return months
        finally:
            con.close()

    def get_payslip(self, employee_code: str, month: str):
        con = self._connect()
        try:
            emp = con.execute(
                "SELECT id, COALESCE(code,'') AS code, COALESCE(name,'') AS name, COALESCE(branch,'') AS branch, COALESCE(job_title,'') AS job_title FROM employees WHERE code = ? LIMIT 1",
                (employee_code,),
            ).fetchone()
            if not emp:
                return None

            line = con.execute(
                """
                SELECT
                    pl.id,
                    COALESCE(pl.base_salary, 0) AS base_salary,
                    COALESCE(pl.days_worked, 0) AS days_worked,
                    COALESCE(pl.app_days, 0) AS app_days,
                    COALESCE(pl.app_amount, 0) AS app_amount,
                    COALESCE(pl.advances_total, 0) AS advances_total,
                    COALESCE(pl.fellowship, 0) AS fellowship,
                    COALESCE(pl.insurance_deduction, COALESCE(pl.insurance_percent, 0), 0) AS insurance_value,
                    COALESCE(pl.commission_manual, COALESCE(pl.commission, 0), 0) AS commission_value,
                    COALESCE(pl.net_salary, 0) AS net_salary,
                    COALESCE(pl.total_due, 0) AS total_due,
                    COALESCE(pl.total_due_with_commission, 0) AS total_due_with_commission,
                    COALESCE(pl.branch_snapshot, COALESCE(pl.employee_branch_snapshot, COALESCE(pr.branch, ''))) AS payroll_branch,
                    COALESCE(pl.category, COALESCE(pr.category, 'normal')) AS category
                FROM payroll_lines pl
                JOIN payroll_runs pr ON pr.id = pl.payroll_run_id
                WHERE pl.employee_id = ? AND pr.month = ?
                ORDER BY pr.id DESC, pl.id DESC
                LIMIT 1
                """,
                (int(emp['id']), month),
            ).fetchone()
            if not line:
                return {
                    'employee': dict(emp),
                    'month': month,
                    'found': False,
                }

            start = f"{month}-01"
            end_year, end_mon = month.split('-')
            y = int(end_year); m = int(end_mon)
            if m == 12:
                next_month = f"{y+1:04d}-01-01"
            else:
                next_month = f"{y:04d}-{m+1:02d}-01"

            adv = con.execute(
                """
                SELECT
                    SUM(CASE WHEN COALESCE(kind,'')='daily' THEN COALESCE(amount,0) ELSE 0 END) AS adv_daily,
                    SUM(CASE WHEN COALESCE(kind,'')='day20' THEN COALESCE(amount,0) ELSE 0 END) AS adv_day20
                FROM advances
                WHERE employee_id = ? AND day >= ? AND day < ?
                """,
                (int(emp['id']), start, next_month),
            ).fetchone()

            basic_salary = float(line['base_salary'] or 0.0)
            days_worked = float(line['days_worked'] or 0.0)
            day_value = (basic_salary / 30.0) if basic_salary else 0.0
            earned_by_days = round(day_value * days_worked, 2)
            adv_daily = float((adv['adv_daily'] if adv else 0.0) or 0.0)
            adv_day20 = float((adv['adv_day20'] if adv else 0.0) or 0.0)
            actual_paid_out = round(float(line['total_due'] or 0.0) + adv_daily + adv_day20, 2)

            return {
                'employee': dict(emp),
                'month': month,
                'found': True,
                'base_salary': round(basic_salary, 2),
                'days_worked': round(days_worked, 2),
                'salary_by_days': earned_by_days,
                'net_salary': round(float(line['net_salary'] or 0.0), 2),
                'app_days': round(float(line['app_days'] or 0.0), 2),
                'app_amount': round(float(line['app_amount'] or 0.0), 2),
                'advances_total': round(float(line['advances_total'] or 0.0), 2),
                'adv_daily': round(adv_daily, 2),
                'adv_day20': round(adv_day20, 2),
                'fellowship': round(float(line['fellowship'] or 0.0), 2),
                'insurance': round(float(line['insurance_value'] or 0.0), 2),
                'commission': round(float(line['commission_value'] or 0.0), 2),
                'total_due': round(float(line['total_due'] or 0.0), 2),
                'total_due_with_commission': round(float(line['total_due_with_commission'] or 0.0), 2),
                'actual_paid_out': actual_paid_out,
                'branch': str(line['payroll_branch'] or emp['branch'] or ''),
                'category': str(line['category'] or 'normal'),
            }
        finally:
            con.close()


class MobilePayslipReviewTab(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.svc = MobilePayslipService()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        filters = QFrame()
        filters.setProperty('card', True)
        fl = QHBoxLayout(filters)
        fl.setContentsMargins(12, 12, 12, 12)
        fl.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText('بحث بالكود أو الاسم')
        self.branch = QComboBox()
        self.branch.addItem('الكل')
        for b in self.svc.list_branches():
            self.branch.addItem(b)
        self.employee = QComboBox()
        self.employee.setMinimumWidth(260)
        self.month = QComboBox()
        for m in self.svc.list_months():
            self.month.addItem(m)
        self.btn_refresh_employees = QPushButton('تحديث الموظفين')
        self.btn_load = QPushButton('عرض كشف الحساب')

        fl.addWidget(self.search, 2)
        fl.addWidget(self.branch, 1)
        fl.addWidget(self.employee, 2)
        fl.addWidget(self.month, 1)
        fl.addWidget(self.btn_refresh_employees)
        fl.addWidget(self.btn_load)

        summary = QFrame()
        summary.setProperty('card', True)
        sl = QVBoxLayout(summary)
        sl.setContentsMargins(12, 12, 12, 12)
        sl.setSpacing(8)

        self.lbl_header = QLabel('كشف حساب الموبايل — اختر موظفًا وشهرًا')
        self.lbl_header.setStyleSheet('font-size:16px;font-weight:900;color:#0f172a;')
        self.lbl_meta = QLabel('')
        self.lbl_meta.setStyleSheet('color:#64748b;font-weight:700;')

        kpi_row = QHBoxLayout()
        self.kpi_basic = QLabel('الأساسي: 0.00')
        self.kpi_due = QLabel('إجمالي المستحق: 0.00')
        self.kpi_paid = QLabel('الفعلي الخارج: 0.00')
        self.kpi_commission = QLabel('العمولة: 0.00')
        for lbl in (self.kpi_basic, self.kpi_due, self.kpi_paid, self.kpi_commission):
            lbl.setStyleSheet('background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;font-weight:900;color:#0f172a;')
            kpi_row.addWidget(lbl, 1)

        self.details = QTableWidget(0, 2)
        self.details.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.details.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.details.setHorizontalHeaderLabels(['البند', 'القيمة'])
        self.details.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.details.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.details.verticalHeader().setVisible(False)

        tip = QLabel('الرقم الرئيسي هنا هو إجمالي المستحق، مع إظهار كل المكونات في صفوف مستقلة داخل الجدول.')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#64748b;font-weight:700;')

        sl.addWidget(self.lbl_header)
        sl.addWidget(self.lbl_meta)
        sl.addLayout(kpi_row)
        sl.addWidget(self.details, 1)
        sl.addWidget(tip)

        root.addWidget(filters)
        root.addWidget(summary, 1)

        self.btn_refresh_employees.clicked.connect(self.load_employees)
        self.search.returnPressed.connect(self.load_employees)
        self.branch.currentIndexChanged.connect(self.load_employees)
        self.btn_load.clicked.connect(self.load_payslip)

        self.load_employees()
        apply_local_popup_fix(self)

    def load_employees(self):
        current_code = self.employee.currentData()
        self.employee.blockSignals(True)
        self.employee.clear()
        rows = self.svc.list_employees(branch=self.branch.currentText(), search=self.search.text())
        for r in rows:
            txt = f"{r['code']} — {r['name']}"
            self.employee.addItem(txt, str(r['code']))
        if current_code:
            idx = self.employee.findData(current_code)
            if idx >= 0:
                self.employee.setCurrentIndex(idx)
        self.employee.blockSignals(False)

    def _set_detail_rows(self, rows):
        self.details.setRowCount(len(rows))
        for i, (label, value) in enumerate(rows):
            item_l = QTableWidgetItem(str(label))
            item_v = QTableWidgetItem(f"{float(value or 0.0):,.2f}")
            if i in (0, 1, 9):
                font = item_l.font(); font.setBold(True); item_l.setFont(font); item_v.setFont(font)
            self.details.setItem(i, 0, item_l)
            self.details.setItem(i, 1, item_v)

    def load_payslip(self):
        code = self.employee.currentData()
        month = self.month.currentText().strip()
        if not code:
            QMessageBox.warning(self, 'كشف الحساب', 'اختر موظفًا أولًا')
            return
        if not month:
            QMessageBox.warning(self, 'كشف الحساب', 'لا يوجد شهر متاح لعرض كشف الحساب')
            return
        data = self.svc.get_payslip(str(code), month)
        if not data or not data.get('employee'):
            QMessageBox.warning(self, 'كشف الحساب', 'تعذر العثور على بيانات الموظف')
            return
        emp = data['employee']
        self.lbl_header.setText(f"كشف حساب الموبايل — {emp.get('name','-')} ({emp.get('code','-')})")
        self.lbl_meta.setText(f"الشهر: {month} | الفرع: {data.get('branch') or emp.get('branch') or '-'} | الوظيفة: {emp.get('job_title') or '-'}")

        if not data.get('found'):
            self.kpi_basic.setText('الأساسي: 0.00')
            self.kpi_due.setText('إجمالي المستحق: 0.00')
            self.kpi_paid.setText('الفعلي الخارج: 0.00')
            self.kpi_commission.setText('العمولة: 0.00')
            self._set_detail_rows([('لا توجد بيانات Payroll محفوظة لهذا الشهر', 0.0)])
            return

        self.kpi_basic.setText(f"الأساسي: {data.get('base_salary',0.0):,.2f}")
        self.kpi_due.setText(f"إجمالي المستحق: {data.get('total_due',0.0):,.2f}")
        self.kpi_paid.setText(f"الفعلي الخارج: {data.get('actual_paid_out',0.0):,.2f}")
        self.kpi_commission.setText(f"العمولة: {data.get('commission',0.0):,.2f}")

        rows = [
            ('المرتب الأساسي', data.get('base_salary', 0.0)),
            ('المستحق حسب أيام العمل', data.get('salary_by_days', 0.0)),
            ('صافي المرتب بعد السلف', data.get('net_salary', 0.0)),
            ('السلف الإجمالية', data.get('advances_total', 0.0)),
            ('السلف اليومية', data.get('adv_daily', 0.0)),
            ('سلف يوم 20', data.get('adv_day20', 0.0)),
            ('التطبيقات', data.get('app_amount', 0.0)),
            ('صندوق الزمالة', data.get('fellowship', 0.0)),
            ('التأمينات', data.get('insurance', 0.0)),
            ('إجمالي المستحق', data.get('total_due', 0.0)),
            ('العمولة', data.get('commission', 0.0)),
            ('إجمالي شامل العمولة', data.get('total_due_with_commission', 0.0)),
            ('الفعلي الخارج خلال الشهر', data.get('actual_paid_out', 0.0)),
        ]
        self._set_detail_rows(rows)


class MobileCenterTab(QWidget):
    def __init__(self, session_factory=None, current_user=None, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        header = QLabel("HR Mobile Center")
        header.setStyleSheet("font-size:18px;font-weight:900;color:#0f172a;")
        sub = QLabel("إعدادات ربط الـ API وإدارة حسابات دخول الموظفين للموبايل باستخدام كود الموظف كيوزر رسمي.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:#64748b;font-weight:700;")

        tabs = QTabWidget()
        self.tabs = tabs
        tabs.addTab(LazyMobileTab(lambda: MobileApiSettingsTab()), "إعدادات الربط")
        tabs.addTab(LazyMobileTab(lambda: MobileApiFoundationTab()), "Admin API")
        tabs.addTab(LazyMobileTab(lambda: MobileSyncMonitorTab()), "Sync Monitor")
        tabs.addTab(LazyMobileTab(lambda: MobileAccountsTab()), "حسابات الموبايل")
        tabs.addTab(LazyMobileTab(lambda: MobileDevicesTab()), "الأجهزة والتوكنات")
        tabs.addTab(LazyMobileTab(lambda: MobileBroadcastTab(current_user=current_user)), "Broadcast Center")
        tabs.addTab(LazyMobileTab(lambda: MobileRequestsTab(current_user=current_user)), "طلبات الموبايل")
        tabs.addTab(LazyMobileTab(lambda: MobileAttendanceTab(current_user=current_user)), "حضور الموبايل")
        tabs.addTab(LazyMobileTab(lambda: MobilePayslipReviewTab()), "كشف الحساب")
        tabs.addTab(LazyMobileTab(lambda: MobileAttendanceAuditTab()), "سجل المراجعة")

        def _ensure_current_loaded(index: int):
            widget = tabs.widget(index)
            if widget is not None and hasattr(widget, 'ensure_loaded'):
                widget.ensure_loaded()

        tabs.currentChanged.connect(_ensure_current_loaded)
        _ensure_current_loaded(0)
        apply_local_popup_fix(self)

        root.addWidget(header)
        root.addWidget(sub)
        root.addWidget(tabs, 1)


class MobileBroadcastService:
    def __init__(self) -> None:
        self.db_path = resolve_db_path("hr.db")
        self._ensure_table()

    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _ensure_table(self) -> None:
        con = self._connect()
        try:
            cur = con.cursor()
            cur.execute("""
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
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_target_type ON notifications_queue(target_type)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_branch ON notifications_queue(branch)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_employee_code ON notifications_queue(employee_code)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_delivery_state ON notifications_queue(delivery_state)")
            con.commit()
        finally:
            con.close()

    def list_branches(self) -> list[str]:
        con = self._connect()
        try:
            rows = con.execute("SELECT DISTINCT COALESCE(branch,'') AS branch FROM employees ORDER BY branch").fetchall()
            return [str(r[0]) for r in rows if str(r[0]).strip()]
        finally:
            con.close()

    def search_employees(self, search: str = ''):
        con = self._connect()
        try:
            sql = """
                SELECT code, name, COALESCE(branch,'') AS branch
                FROM employees
                WHERE (?='' OR code LIKE ? OR name LIKE ?)
                ORDER BY name
                LIMIT 100
            """
            like = f"%{search.strip()}%"
            return con.execute(sql, (search.strip(), like, like)).fetchall()
        finally:
            con.close()

    def queue_notification(self, *, title: str, message: str, target_type: str, target_value: str = '', sent_by: str = '') -> int:
        title = (title or '').strip()
        message = (message or '').strip()
        if not title or not message:
            raise ValueError("العنوان والرسالة مطلوبان")
        target_type = (target_type or 'all').strip()
        target_value = (target_value or '').strip()

        con = self._connect()
        try:
            cur = con.cursor()
            if target_type == 'all':
                cur.execute("""
                    INSERT INTO notifications_queue(title, message, target_type, target_value, sent_by, notes)
                    VALUES(?,?,?,?,?,?)
                """, (title, message, 'all', '', sent_by, 'Broadcast to all'))
            elif target_type == 'branch':
                cur.execute("""
                    INSERT INTO notifications_queue(title, message, target_type, target_value, branch, sent_by, notes)
                    VALUES(?,?,?,?,?,?,?)
                """, (title, message, 'branch', target_value, target_value, sent_by, f'Broadcast to branch: {target_value}'))
            elif target_type == 'employee':
                row = con.execute("SELECT code, COALESCE(name,'') AS name, COALESCE(branch,'') AS branch FROM employees WHERE code=?", (target_value,)).fetchone()
                emp_name = row['name'] if row else ''
                branch = row['branch'] if row else ''
                cur.execute("""
                    INSERT INTO notifications_queue(title, message, target_type, target_value, employee_code, employee_name, branch, sent_by, notes)
                    VALUES(?,?,?,?,?,?,?, ?,?)
                """, (title, message, 'employee', target_value, target_value, emp_name, branch, sent_by, f'Notification to employee: {target_value}'))
            else:
                raise ValueError("نوع الإرسال غير معروف")
            con.commit()
            return int(cur.lastrowid or 0)
        finally:
            con.close()

    def list_notifications(self, *, search: str = '', target_type: str = 'الكل', delivery_state: str = 'الكل'):
        con = self._connect()
        try:
            sql = """
                SELECT id, title, message, target_type, target_value, branch, employee_code, employee_name,
                       delivery_state, read_state, created_at, sent_by, notes
                FROM notifications_queue
                WHERE 1=1
            """
            params = []
            if search.strip():
                sql += " AND (title LIKE ? OR message LIKE ? OR employee_code LIKE ? OR employee_name LIKE ? OR branch LIKE ?)"
                like = f"%{search.strip()}%"
                params += [like, like, like, like, like]
            if target_type != 'الكل':
                sql += " AND target_type=?"
                params.append(target_type)
            if delivery_state != 'الكل':
                sql += " AND delivery_state=?"
                params.append(delivery_state)
            sql += " ORDER BY id DESC LIMIT 500"
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def counts(self):
        con = self._connect()
        try:
            total = con.execute("SELECT COUNT(*) FROM notifications_queue").fetchone()[0]
            queued = con.execute("SELECT COUNT(*) FROM notifications_queue WHERE delivery_state='queued'").fetchone()[0]
            delivered = con.execute("SELECT COUNT(*) FROM notifications_queue WHERE delivery_state='delivered'").fetchone()[0]
            read = con.execute("SELECT COUNT(*) FROM notifications_queue WHERE read_state='read'").fetchone()[0]
            return {'total': total, 'queued': queued, 'delivered': delivered, 'read': read}
        finally:
            con.close()




class MobileBroadcastTab(QWidget):
    def __init__(self, current_user=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.current_user = current_user or "superadmin"
        self.svc = MobileBroadcastService()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        top_card = QFrame()
        form = QFormLayout(top_card)
        form.setContentsMargins(12, 12, 12, 12)
        form.setSpacing(8)

        self.title_edit = QLineEdit()
        self.msg_edit = QTextEdit()
        self.msg_edit.setMinimumHeight(90)
        self.target_type = QComboBox()
        self.target_type.addItems(['all', 'branch', 'employee'])
        self.target_value = QLineEdit()
        self.target_value.setPlaceholderText("اسم الفرع أو كود الموظف حسب النوع")
        self.branch_combo = QComboBox()
        self.branch_combo.addItem('اختر فرعًا')
        for b in self.svc.list_branches():
            self.branch_combo.addItem(b)

        target_row = QHBoxLayout()
        target_row.addWidget(QLabel("النوع"))
        target_row.addWidget(self.target_type)
        target_row.addWidget(QLabel("الفرع السريع"))
        target_row.addWidget(self.branch_combo)
        target_row.addWidget(self.target_value, 1)

        form.addRow("عنوان الإشعار", self.title_edit)
        form.addRow("الرسالة", self.msg_edit)
        form.addRow("الاستهداف", target_row)

        send_row = QHBoxLayout()
        self.btn_send = QPushButton("إرسال")
        self.btn_clear = QPushButton("مسح")
        send_row.addWidget(self.btn_send)
        send_row.addWidget(self.btn_clear)
        send_row.addStretch(1)
        form.addRow(send_row)

        kpi_row = QHBoxLayout()
        self.kpi_total = QLabel("الإجمالي: 0")
        self.kpi_queued = QLabel("Queued: 0")
        self.kpi_delivered = QLabel("Delivered: 0")
        self.kpi_read = QLabel("Read: 0")
        for w in [self.kpi_total, self.kpi_queued, self.kpi_delivered, self.kpi_read]:
            w.setStyleSheet("padding:6px 10px;border:1px solid #d7e0ea;border-radius:10px;font-weight:800;")
            kpi_row.addWidget(w)
        kpi_row.addStretch(1)

        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("بحث في العنوان/الرسالة/الموظف/الفرع")
        self.filter_target = QComboBox()
        self.filter_target.addItems(['الكل', 'all', 'branch', 'employee'])
        self.filter_state = QComboBox()
        self.filter_state.addItems(['الكل', 'queued', 'delivered'])
        self.btn_refresh = QPushButton("تحديث")
        filter_row.addWidget(self.search_edit, 1)
        filter_row.addWidget(self.filter_target)
        filter_row.addWidget(self.filter_state)
        filter_row.addWidget(self.btn_refresh)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "م", "العنوان", "الاستهداف", "القيمة", "الفرع", "الموظف", "الحالة", "الوقت", "المرسل"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        hint = QLabel("هذا المركز يبني طابور رسائل محلي/إداري آمن تمهيدًا لربطه مع backend الخاص بك لاحقًا.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#64748b;font-weight:700;")

        root.addWidget(top_card)
        root.addLayout(kpi_row)
        root.addLayout(filter_row)
        root.addWidget(self.table, 1)
        root.addWidget(hint)

        self.target_type.currentTextChanged.connect(self._sync_target_hint)
        self.branch_combo.currentTextChanged.connect(self._branch_selected)
        self.btn_send.clicked.connect(self.send_notification)
        self.btn_clear.clicked.connect(self.clear_form)
        self.btn_refresh.clicked.connect(self.reload_history)
        self.search_edit.textChanged.connect(lambda _: self.reload_history())
        self.filter_target.currentTextChanged.connect(lambda _: self.reload_history())
        self.filter_state.currentTextChanged.connect(lambda _: self.reload_history())

        self._sync_target_hint()
        self.reload_history()
        apply_local_popup_fix(self)

    def _branch_selected(self, text: str):
        if self.target_type.currentText() == 'branch' and text and text != 'اختر فرعًا':
            self.target_value.setText(text)

    def _sync_target_hint(self):
        t = self.target_type.currentText()
        if t == 'all':
            self.target_value.setEnabled(False)
            self.target_value.setPlaceholderText("سيتم الإرسال لكل الموظفين")
            self.target_value.clear()
        elif t == 'branch':
            self.target_value.setEnabled(True)
            self.target_value.setPlaceholderText("اكتب اسم الفرع أو اختره")
        else:
            self.target_value.setEnabled(True)
            self.target_value.setPlaceholderText("اكتب كود الموظف مثل EMP0001")

    def clear_form(self):
        self.title_edit.clear()
        self.msg_edit.clear()
        self.target_type.setCurrentIndex(0)
        self.branch_combo.setCurrentIndex(0)
        self.target_value.clear()

    def send_notification(self):
        try:
            row_id = self.svc.queue_notification(
                title=self.title_edit.text(),
                message=self.msg_edit.toPlainText(),
                target_type=self.target_type.currentText(),
                target_value=self.target_value.text(),
                sent_by=str(self.current_user),
            )
            QMessageBox.information(self, "تم", f"تم إدخال الرسالة في الطابور بنجاح (#{row_id})")
            self.clear_form()
            self.reload_history()
        except Exception as e:
            QMessageBox.warning(self, "خطأ", str(e))

    def reload_history(self):
        counts = self.svc.counts()
        self.kpi_total.setText(f"الإجمالي: {counts['total']}")
        self.kpi_queued.setText(f"Queued: {counts['queued']}")
        self.kpi_delivered.setText(f"Delivered: {counts['delivered']}")
        self.kpi_read.setText(f"Read: {counts['read']}")

        rows = self.svc.list_notifications(
            search=self.search_edit.text(),
            target_type=self.filter_target.currentText(),
            delivery_state=self.filter_state.currentText(),
        )
        self.table.setRowCount(0)
        for r in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            vals = [
                r['id'], r['title'], r['target_type'], r['target_value'] or '',
                r['branch'] or '', (r['employee_name'] or r['employee_code'] or ''),
                r['delivery_state'], r['created_at'] or '', r['sent_by'] or ''
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if c == 6:
                    state = str(v)
                    if state == 'queued':
                        item.setBackground(QColor("#fff3cd"))
                    elif state == 'delivered':
                        item.setBackground(QColor("#d1fae5"))
                self.table.setItem(row, c, item)

