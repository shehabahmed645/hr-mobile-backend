
from __future__ import annotations

from datetime import datetime, date
from pathlib import Path
import json

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QCalendarWidget, QGridLayout, QLineEdit, QFileDialog, QMessageBox, QComboBox
)
from sqlalchemy import text


def _startup_target_geometry(scale_w=0.92, scale_h=0.90, min_w=1180, min_h=760, max_w=1600, max_h=980):
    from PySide6.QtGui import QGuiApplication
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return None
    ag = screen.availableGeometry()
    sw, sh = ag.width(), ag.height()
    target_w = max(min_w, min(int(sw * scale_w), max_w, sw - 24 if sw > 40 else sw))
    target_h = max(min_h, min(int(sh * scale_h), max_h, sh - 24 if sh > 40 else sh))
    x = ag.x() + max(0, (sw - target_w) // 2)
    y = ag.y() + max(0, (sh - target_h) // 2)
    return (x, y, target_w, target_h)



def _resource(base_file: str, rel: str) -> str:
    return str(Path(base_file).resolve().parent / rel)


class RingGauge(QWidget):
    def __init__(self, value: int = 70, title: str = "", subtitle: str = "", accent: str = "#7C6BFF", compact: bool = False, parent=None):
        super().__init__(parent)
        self.value = max(0, min(100, int(value)))
        self.title = title
        self.subtitle = subtitle
        self.accent = QColor(accent)
        self.compact = compact
        if compact:
            self.setMinimumSize(140, 140)
        else:
            self.setMinimumSize(170, 170)

    def sizeHint(self):
        return QSize(150, 150) if self.compact else QSize(190, 190)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        margin = 18 if self.compact else 14
        ring_w = 12 if self.compact else 14
        rect = self.rect().adjusted(margin, margin, -margin, -margin)

        pen = QPen(QColor("#303448"), ring_w)
        p.setPen(pen)
        p.drawArc(rect, 225 * 16, -270 * 16)

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, self.accent.lighter(115))
        grad.setColorAt(1.0, QColor("#4CC9F0"))
        pen = QPen(grad, ring_w)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        span = int(-270 * 16 * (self.value / 100.0))
        p.drawArc(rect, 225 * 16, span)

        if self.compact:
            value_rect = self.rect().adjusted(0, 42, 0, -62)
            title_rect = self.rect().adjusted(10, 82, -10, -34)
            sub_rect = self.rect().adjusted(12, 108, -12, -8)
            value_font = QFont("Arial", 11, QFont.Bold)
            text_font = QFont("Arial", 9)
        else:
            value_rect = self.rect().adjusted(0, 48, 0, -70)
            title_rect = self.rect().adjusted(10, 92, -10, -38)
            sub_rect = self.rect().adjusted(14, 122, -14, -12)
            value_font = QFont("Arial", 12, QFont.Bold)
            text_font = QFont("Arial", 10)

        p.setPen(QColor("#F7F8FC"))
        p.setFont(value_font)
        p.drawText(value_rect, Qt.AlignHCenter | Qt.AlignTop, f"{self.value}%")

        p.setPen(QColor("#D5D8E7"))
        p.setFont(text_font)
        p.drawText(title_rect, Qt.AlignHCenter | Qt.TextWordWrap, self.title)

        p.setPen(QColor("#8E95B8"))
        p.drawText(sub_rect, Qt.AlignHCenter | Qt.TextWordWrap, self.subtitle)


class StatCard(QFrame):
    def __init__(self, title: str, value: str, subtitle: str = "", accent: str = "#7C6BFF", parent=None):
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setStyleSheet(f"""
        QFrame#statCard {{
            background: #121827;
            border: 1px solid #222A3F;
            border-radius: 22px;
        }}
        QLabel#title {{ color: #B6BED8; font-size: 11px; }}
        QLabel#value {{ color: white; font-size: 28px; font-weight: 700; }}
        QLabel#accent {{
            background: {accent};
            min-height: 4px; max-height: 4px; border-radius: 2px;
        }}
        QLabel#sub {{ color: #8088A7; font-size: 10px; }}
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        bar = QLabel(); bar.setObjectName("accent")
        lay.addWidget(bar)
        t = QLabel(title); t.setObjectName("title"); t.setAlignment(Qt.AlignRight)
        v = QLabel(str(value)); v.setObjectName("value"); v.setAlignment(Qt.AlignRight)
        s = QLabel(subtitle); s.setObjectName("sub"); s.setAlignment(Qt.AlignRight)
        lay.addWidget(t); lay.addWidget(v); lay.addWidget(s)


class ActionCard(QPushButton):
    def __init__(self, title: str, subtitle: str = "", target: str | None = None, parent=None):
        super().__init__(parent)
        self.setText("")
        self.target = target or title
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(86)
        self.setStyleSheet("""
        QPushButton {
            background: #121827;
            border: 1px solid #222A3F;
            border-radius: 22px;
            text-align: right;
        }
        QPushButton:hover { border-color: #7C6BFF; background: #151C2E; }
        QLabel#t { color: white; font-size: 15px; font-weight: 700; }
        QLabel#s { color: #97A0C0; font-size: 10px; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)
        self.t = QLabel(title); self.t.setObjectName("t"); self.t.setAlignment(Qt.AlignRight)
        self.s = QLabel(subtitle); self.s.setObjectName("s"); self.s.setAlignment(Qt.AlignRight)
        lay.addWidget(self.t); lay.addWidget(self.s)




class AlertCard(QFrame):
    def __init__(self, title: str, subtitle: str = '', accent: str = '#7C6BFF', parent=None):
        super().__init__(parent)
        self.setObjectName('alertCard')
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        dot = QLabel('')
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background:{accent}; border-radius:6px;")
        txt = QVBoxLayout(); txt.setSpacing(2)
        t = QLabel(title); t.setObjectName('alertTitle'); t.setAlignment(Qt.AlignRight)
        s = QLabel(subtitle); s.setObjectName('alertSub'); s.setAlignment(Qt.AlignRight)
        txt.addWidget(t); txt.addWidget(s)
        lay.addLayout(txt,1)
        lay.addWidget(dot,0,Qt.AlignVCenter)

class WelcomeHubDialog(QDialog):
    def __init__(self, Session, user, parent=None):
        super().__init__(parent)
        self.Session = Session
        self.user = user
        self._theme = "dark"
        self._base_file = __file__
        self._page_settings = self._load_page_settings()
        self._theme_mode = self._page_settings.get("theme_mode", "rotate")
        self.setWindowTitle("Welcome Hub")
        try:
            self.setWindowFlags((self.windowFlags() | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint) & ~Qt.WindowContextHelpButtonHint)
        except Exception:
            pass
        self.setLayoutDirection(Qt.RightToLeft)
        target = _startup_target_geometry(scale_w=0.92, scale_h=0.90, min_w=1180, min_h=760, max_w=1500, max_h=920)
        if target:
            x, y, w, h = target
            self.resize(w, h)
            self.move(x, y)
        else:
            self.resize(1480, 860)
        self.setMinimumSize(1180, 760)
        self._metrics = self._load_metrics()
        self._build()
        self._apply_rotating_theme()
        self._start_clock()

    def _safe_scalar(self, session, sql: str, default=0):
        try:
            val = session.execute(text(sql)).scalar()
            return default if val is None else val
        except Exception:
            return default

    def _safe_rows(self, session, sql: str):
        try:
            return session.execute(text(sql)).mappings().all()
        except Exception:
            return []

    def _load_metrics(self):
        data = {
            "employees": 0,
            "active_employees": 0,
            "branches": 0,
            "alerts": 0,
            "health_alerts": 0,
            "id_alerts": 0,
            "payroll": 0.0,
            "attendance_today": 0,
            "absent_today": 0,
            "advances": 0.0,
            "insured": 0,
            "users": 0,
            "tips": 0.0,
            "last_payroll_month": "-",
            "urgent_items": [],
            "top_branch": "-",
            "top_branch_att": 0,
            "attendance_rate": 0,
            "insured_rate": 0,
            "alerts_rate": 0,
        }
        try:
            with self.Session() as s:
                data["employees"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM employees", 0) or 0)
                data["active_employees"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM employees WHERE COALESCE(is_active,1)=1", data["employees"]) or 0)
                data["branches"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM branches", 0) or 0)
                data["users"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM users", 0) or 0)
                data["insured"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM employees WHERE TRIM(COALESCE(insurance,''))='مؤمن عليه'", 0) or 0)
                data["payroll"] = float(self._safe_scalar(s, "SELECT COALESCE(SUM(net_salary),0) FROM payroll_lines", 0.0) or 0.0)
                data["advances"] = float(self._safe_scalar(s, "SELECT COALESCE(SUM(amount),0) FROM advances WHERE strftime('%Y-%m', day)=strftime('%Y-%m','now')", 0.0) or 0.0)
                data["tips"] = float(self._safe_scalar(s, "SELECT COALESCE(SUM(amount),0) FROM tips WHERE strftime('%Y-%m', day)=strftime('%Y-%m','now')", 0.0) or 0.0)
                data["attendance_today"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM attendance WHERE date(day)=date('now') AND COALESCE(absent,0)=0", 0) or 0)
                data["absent_today"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM attendance WHERE date(day)=date('now') AND COALESCE(absent,0)=1", 0) or 0)
                data["health_alerts"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM employees WHERE health_cert_end IS NOT NULL AND date(health_cert_end) <= date('now','+30 day')", 0) or 0)
                data["id_alerts"] = int(self._safe_scalar(s, "SELECT COUNT(*) FROM employees WHERE national_id_end IS NOT NULL AND date(national_id_end) <= date('now','+30 day')", 0) or 0)
                data["alerts"] = data["health_alerts"] + data["id_alerts"]

                payroll_month = self._safe_rows(s, "SELECT month, year FROM payroll_runs ORDER BY COALESCE(year,0) DESC, COALESCE(month,0) DESC LIMIT 1")
                if payroll_month:
                    data["last_payroll_month"] = f"{payroll_month[0].get('year','')}-{int(payroll_month[0].get('month',0) or 0):02d}"

                urgent_sql = """
                    SELECT name, branch, 'شهادة صحية' AS kind,
                           CAST(julianday(health_cert_end) - julianday('now') AS INTEGER) AS days_left
                    FROM employees
                    WHERE health_cert_end IS NOT NULL AND date(health_cert_end) <= date('now','+30 day')
                    ORDER BY date(health_cert_end) ASC LIMIT 3
                """
                urgent = self._safe_rows(s, urgent_sql)
                urgent += self._safe_rows(s, """
                    SELECT name, branch, 'بطاقة شخصية' AS kind,
                           CAST(julianday(national_id_end) - julianday('now') AS INTEGER) AS days_left
                    FROM employees
                    WHERE national_id_end IS NOT NULL AND date(national_id_end) <= date('now','+30 day')
                    ORDER BY date(national_id_end) ASC LIMIT 3
                """)
                if not urgent:
                    urgent = [
                        {"name": "لا توجد تنبيهات حرجة الآن", "branch": "", "kind": "النظام", "days_left": 0},
                        {"name": f"إجمالي سلف الشهر {int(data['advances'])}", "branch": "", "kind": "السلف", "days_left": 0},
                        {"name": f"سجلات حضور اليوم {data['attendance_today']}", "branch": "", "kind": "الحضور", "days_left": 0},
                    ]
                data["urgent_items"] = urgent[:3]

                top_branch_rows = self._safe_rows(s, """
                    SELECT branch, COUNT(*) AS c
                    FROM attendance a JOIN employees e ON e.id=a.employee_id
                    WHERE date(a.day)=date('now') AND COALESCE(a.absent,0)=0
                    GROUP BY branch ORDER BY c DESC LIMIT 1
                """)
                if top_branch_rows:
                    data["top_branch"] = top_branch_rows[0].get("branch") or "-"
                    data["top_branch_att"] = int(top_branch_rows[0].get("c") or 0)
        except Exception:
            pass

        emp_base = max(1, int(data["active_employees"] or data["employees"] or 1))
        data["attendance_rate"] = min(100, round((float(data["attendance_today"]) / emp_base) * 100))
        data["insured_rate"] = min(100, round((float(data["insured"]) / emp_base) * 100))
        data["alerts_rate"] = min(100, round((float(data["alerts"]) / emp_base) * 100))
        return data

    def _build_urgent_item(self, title: str, subtitle: str, color: str, button_text: str = "عرض"):
        r = QFrame(); r.setObjectName("sessionItem")
        rr = QHBoxLayout(r); rr.setContentsMargins(10, 9, 10, 9); rr.setSpacing(8)
        c = QLabel(); c.setFixedWidth(4); c.setStyleSheet(f"background:{color}; border-radius:2px;")
        txt = QVBoxLayout()
        t = QLabel(title); t.setObjectName("sessionTitle")
        s = QLabel(subtitle); s.setObjectName("sessionSub")
        txt.addWidget(t); txt.addWidget(s)
        r.setMinimumHeight(48)
        btn = QPushButton(button_text); btn.setObjectName("smallAccent")
        rr.addWidget(c); rr.addLayout(txt, 1); rr.addWidget(btn)
        return r


    def _settings_path(self):
        return Path(__file__).resolve().parent / ".welcome_page_settings.json"

    def _load_page_settings(self):
        try:
            p = self._settings_path()
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {"profile_image": "", "theme_mode": "rotate", "brand_title": "HR System Pro", "brand_subtitle": "Welcome Hub", "display_name": "", "display_role": "", "hero_greeting": "", "hero_message": "", "promo_title": "نسخة احترافية", "promo_subtitle": "إدارة أسهل.. وقرارات أدق"}

    def _save_page_settings(self):
        try:
            self._page_settings["theme_mode"] = getattr(self, "_theme_mode", "rotate")
            self._settings_path().write_text(json.dumps(self._page_settings, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _apply_avatar_visual(self):
        try:
            path = (self._page_settings or {}).get("profile_image", "")
            if getattr(self, "avatar", None) is None:
                return
            if path and os.path.exists(path):
                pm = QPixmap(path)
                if not pm.isNull():
                    pm = pm.scaled(self.avatar.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                    self.avatar.setPixmap(pm)
                    self.avatar.setText("")
                    self.avatar.setStyleSheet("border-radius:21px; border:1px solid rgba(255,255,255,0.16);")
                    return
            self.avatar.setPixmap(QPixmap())
            self.avatar.setText("A")
        except Exception:
            pass

    def _open_page_settings(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("إعدادات الواجهة الافتتاحية")
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.resize(520, 320)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(12)

        title = QLabel("إعدادات خاصة بالواجهة الافتتاحية فقط")
        title.setStyleSheet("font-size:18px; font-weight:800;")
        lay.addWidget(title, 0, Qt.AlignRight)

        img_row = QFrame()
        img_l = QHBoxLayout(img_row)
        img_l.setContentsMargins(0,0,0,0)
        img_l.setSpacing(10)
        img_preview = QLabel()
        img_preview.setFixedSize(72, 72)
        img_preview.setAlignment(Qt.AlignCenter)
        img_preview.setStyleSheet("border-radius:36px; border:1px solid #CBD5E1; background: rgba(255,255,255,0.06);")
        current_path = (self._page_settings or {}).get("profile_image", "")
        if current_path and os.path.exists(current_path):
            pm = QPixmap(current_path)
            if not pm.isNull():
                img_preview.setPixmap(pm.scaled(img_preview.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else:
            img_preview.setText("👤")

        img_btns = QVBoxLayout()
        btn_pick = QPushButton("اختيار صورة بروفايل")
        btn_clear = QPushButton("إزالة الصورة")
        img_path_label = QLabel(current_path or "لا توجد صورة مخصصة")
        img_path_label.setWordWrap(True)
        img_path_label.setStyleSheet("font-size:12px; color:#64748B;")
        img_btns.addWidget(btn_pick)
        img_btns.addWidget(btn_clear)
        img_btns.addWidget(img_path_label)
        img_btns.addStretch(1)
        img_l.addLayout(img_btns, 1)
        img_l.addWidget(img_preview, 0)
        lay.addWidget(img_row)

        form_box = QFrame()
        form_l = QGridLayout(form_box)
        form_l.setContentsMargins(0,0,0,0)
        form_l.setHorizontalSpacing(10)
        form_l.setVerticalSpacing(8)

        name_edit = QLineEdit((self._page_settings or {}).get("display_name", ""))
        role_edit = QLineEdit((self._page_settings or {}).get("display_role", ""))
        brand_edit = QLineEdit((self._page_settings or {}).get("brand_title", "HR System Pro"))
        brand_sub_edit = QLineEdit((self._page_settings or {}).get("brand_subtitle", "Welcome Hub"))
        greet_edit = QLineEdit((self._page_settings or {}).get("hero_greeting", ""))
        msg_edit = QLineEdit((self._page_settings or {}).get("hero_message", ""))
        promo_title_edit = QLineEdit((self._page_settings or {}).get("promo_title", "نسخة احترافية"))
        promo_sub_edit = QLineEdit((self._page_settings or {}).get("promo_subtitle", "إدارة أسهل.. وقرارات أدق"))

        form_l.addWidget(QLabel("الاسم الظاهر"), 0, 1)
        form_l.addWidget(name_edit, 0, 0)
        form_l.addWidget(QLabel("الصفة الظاهرة"), 1, 1)
        form_l.addWidget(role_edit, 1, 0)
        form_l.addWidget(QLabel("اسم النظام"), 2, 1)
        form_l.addWidget(brand_edit, 2, 0)
        form_l.addWidget(QLabel("العنوان الفرعي"), 3, 1)
        form_l.addWidget(brand_sub_edit, 3, 0)
        form_l.addWidget(QLabel("نص الترحيب"), 4, 1)
        form_l.addWidget(greet_edit, 4, 0)
        form_l.addWidget(QLabel("رسالة الواجهة"), 5, 1)
        form_l.addWidget(msg_edit, 5, 0)
        form_l.addWidget(QLabel("عنوان البطاقة الجانبية"), 6, 1)
        form_l.addWidget(promo_title_edit, 6, 0)
        form_l.addWidget(QLabel("وصف البطاقة الجانبية"), 7, 1)
        form_l.addWidget(promo_sub_edit, 7, 0)
        lay.addWidget(form_box)

        theme_box = QFrame()
        theme_l = QVBoxLayout(theme_box)
        theme_l.setContentsMargins(0,0,0,0)
        theme_l.setSpacing(8)
        theme_title = QLabel("نمط الواجهة الافتتاحية")
        theme_title.setStyleSheet("font-size:15px; font-weight:700;")
        theme_combo = QComboBox()
        theme_combo.addItem("تبديل تلقائي", "rotate")
        theme_combo.addItem("Dark A", "dark_a")
        theme_combo.addItem("Dark B", "dark_b")
        theme_combo.addItem("Light A", "light_a")
        theme_combo.addItem("Light B", "light_b")
        mode = getattr(self, "_theme_mode", "rotate")
        idx = max(0, theme_combo.findData(mode))
        theme_combo.setCurrentIndex(idx)
        theme_l.addWidget(theme_title, 0, Qt.AlignRight)
        theme_l.addWidget(theme_combo)
        lay.addWidget(theme_box)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        btn_save = QPushButton("حفظ")
        btn_save.setObjectName("primary")
        btn_cancel = QPushButton("إغلاق")
        action_row.addStretch(1)
        action_row.addWidget(btn_cancel)
        action_row.addWidget(btn_save)
        lay.addLayout(action_row)

        chosen = {"path": current_path}

        def pick_image():
            f, _ = QFileDialog.getOpenFileName(dlg, "اختر صورة البروفايل", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
            if not f:
                return
            chosen["path"] = f
            pm = QPixmap(f)
            if not pm.isNull():
                img_preview.setPixmap(pm.scaled(img_preview.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
                img_preview.setText("")
            img_path_label.setText(f)

        def clear_image():
            chosen["path"] = ""
            img_preview.setPixmap(QPixmap())
            img_preview.setText("👤")
            img_path_label.setText("لا توجد صورة مخصصة")

        def save_settings():
            self._page_settings["profile_image"] = chosen["path"]
            self._page_settings["display_name"] = name_edit.text().strip()
            self._page_settings["display_role"] = role_edit.text().strip()
            self._page_settings["brand_title"] = brand_edit.text().strip() or "HR System Pro"
            self._page_settings["brand_subtitle"] = brand_sub_edit.text().strip() or "Welcome Hub"
            self._page_settings["hero_greeting"] = greet_edit.text().strip()
            self._page_settings["hero_message"] = msg_edit.text().strip()
            self._page_settings["promo_title"] = promo_title_edit.text().strip() or "نسخة احترافية"
            self._page_settings["promo_subtitle"] = promo_sub_edit.text().strip() or "إدارة أسهل.. وقرارات أدق"
            self._theme_mode = theme_combo.currentData()
            self._save_page_settings()
            self._apply_avatar_visual()
            try:
                if self._theme_mode == "rotate":
                    self._apply_rotating_theme()
                elif self._theme_mode == "dark_a":
                    self._apply_dark_a()
                elif self._theme_mode == "dark_b":
                    self._apply_dark_b()
                elif self._theme_mode == "light_a":
                    self._apply_light_a()
                else:
                    self._apply_light_b()
            except Exception:
                pass
            dlg.accept()

        btn_pick.clicked.connect(pick_image)
        btn_clear.clicked.connect(clear_image)
        btn_cancel.clicked.connect(dlg.reject)
        btn_save.clicked.connect(save_settings)
        dlg.exec()
    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(16)
        self._quick_target = None

        # ===== Sidebar =====
        self.sidebar = QFrame(); self.sidebar.setObjectName("sidebar"); self.sidebar.setFixedWidth(250)
        sb = QVBoxLayout(self.sidebar); sb.setContentsMargins(18, 18, 18, 18); sb.setSpacing(14)

        brand = QFrame(); brand.setObjectName('brandCard')
        bl = QHBoxLayout(brand); bl.setContentsMargins(14, 12, 14, 12); bl.setSpacing(12)
        brand_icon = QLabel('HR'); brand_icon.setObjectName('brandIcon'); brand_icon.setAlignment(Qt.AlignCenter); brand_icon.setFixedSize(42,42)
        btxt = QVBoxLayout(); btxt.setSpacing(1)
        logo = QLabel((self._page_settings or {}).get('brand_title') or 'HR System Pro'); logo.setObjectName('logo')
        sub = QLabel((self._page_settings or {}).get('brand_subtitle') or 'Welcome Hub'); sub.setObjectName('sublogo')
        btxt.addWidget(logo); btxt.addWidget(sub)
        bl.addWidget(brand_icon); bl.addLayout(btxt,1)
        sb.addWidget(brand)

        nav_items = [
            ('Welcome Hub', None),
            ('نظرة عامة', None),
            ('المؤشرات المباشرة', None),
            ('تقويم اليوم', None),
            ('تنبيهات الوثائق', None),
            ('المرتبات', 'payroll'),
            ('السلف', 'advances'),
            ('الموظفون', 'employees'),
            ('التقارير', 'dashboard'),
            ('دخول النظام', None),
        ]
        for i,(item,target) in enumerate(nav_items):
            btn = QPushButton(item); btn.setObjectName('navBtn')
            btn.setCursor(Qt.PointingHandCursor)
            if i == 0: btn.setProperty('active', True)
            if target:
                btn.clicked.connect(lambda _=False, key=target: self._accept_and_route(key))
            elif 'دخول النظام' in item:
                btn.clicked.connect(self.accept)
            sb.addWidget(btn)

        sb.addStretch(1)
        promo = QFrame(); promo.setObjectName('promoCard')
        pl = QVBoxLayout(promo); pl.setContentsMargins(16,16,16,16); pl.setSpacing(6)
        crown = QLabel((self._page_settings or {}).get('promo_title') or 'نسخة احترافية'); crown.setObjectName('promoTitle'); crown.setAlignment(Qt.AlignRight)
        psub = QLabel((self._page_settings or {}).get('promo_subtitle') or 'إدارة أسهل.. وقرارات أدق'); psub.setObjectName('promoSub'); psub.setAlignment(Qt.AlignRight)
        up = QPushButton('ترقية الآن'); up.setObjectName('primary')
        pl.addWidget(crown); pl.addWidget(psub); pl.addWidget(up)
        sb.addWidget(promo)

        self.enter_btn = QPushButton('جاهز للدخول'); self.enter_btn.setObjectName('enter'); self.enter_btn.clicked.connect(self.accept)
        sb.addWidget(self.enter_btn)
        root.addWidget(self.sidebar)

        # ===== Main area =====
        main = QVBoxLayout(); main.setSpacing(16)

        top = QFrame(); top.setObjectName('top')
        tl = QHBoxLayout(top); tl.setContentsMargins(16, 14, 16, 14); tl.setSpacing(12)
        left_tools = QHBoxLayout(); left_tools.setSpacing(10)
        self.win_min_btn = QPushButton('—'); self.win_min_btn.setObjectName('winBtn'); self.win_min_btn.setFixedSize(36, 36); self.win_min_btn.clicked.connect(self.showMinimized)
        self.win_max_btn = QPushButton('▢'); self.win_max_btn.setObjectName('winBtn'); self.win_max_btn.setFixedSize(36, 36); self.win_max_btn.clicked.connect(self._toggle_window_state)
        self.win_close_btn = QPushButton('✕'); self.win_close_btn.setObjectName('winCloseBtn'); self.win_close_btn.setFixedSize(36, 36); self.win_close_btn.clicked.connect(self.reject)
        self.open_btn = QPushButton('دخول للنظام'); self.open_btn.setObjectName('primary'); self.open_btn.clicked.connect(self.accept)
        self.light_btn = QPushButton('☀'); self.light_btn.setFixedWidth(42); self.dark_btn = QPushButton('🌙'); self.dark_btn.setFixedWidth(42)
        self.dark_btn.clicked.connect(self._apply_dark_b); self.light_btn.clicked.connect(self._apply_light_b)
        bell = QPushButton('🔔'); bell.setFixedWidth(42)
        apps = QPushButton('▦'); apps.setFixedWidth(42)
        for w in [self.win_min_btn, self.win_max_btn, self.win_close_btn, self.open_btn, self.light_btn, self.dark_btn, bell, apps]: left_tools.addWidget(w)

        self.search = QLineEdit(); self.search.setPlaceholderText('ابحث عن موظف ، فرع ، أو تقرير ...'); self.search.setMinimumWidth(420)
        self.clock_label = QLabel(''); self.clock_label.setObjectName('clock')

        self.avatar = QLabel('A'); self.avatar.setObjectName('avatar'); self.avatar.setAlignment(Qt.AlignCenter); self.avatar.setFixedSize(42,42)
        user_box = QVBoxLayout(); user_box.setSpacing(0)
        self.user_name = QLabel((self._page_settings or {}).get('display_name') or getattr(self.user, 'username', 'admin')); self.user_name.setObjectName('user')
        user_sub = QLabel((self._page_settings or {}).get('display_role') or getattr(self.user, 'role', None) or 'superadmin'); user_sub.setObjectName('userSub')
        user_box.addWidget(self.user_name); user_box.addWidget(user_sub)

        tl.addLayout(left_tools)
        tl.addStretch(1)
        tl.addWidget(self.search)
        tl.addStretch(1)
        tl.addWidget(self.clock_label)
        tl.addSpacing(10)
        tl.addLayout(user_box)
        settings_btn = QPushButton('⚙'); settings_btn.setFixedWidth(42); settings_btn.clicked.connect(self._open_page_settings)
        tl.addWidget(settings_btn)
        tl.addWidget(self.avatar)
        main.addWidget(top)

        hero_row = QHBoxLayout(); hero_row.setSpacing(16)
        # summary card on right in RTL appears first
        summary = QFrame(); summary.setObjectName('summaryHero'); summary.setMinimumHeight(198)
        sl = QVBoxLayout(summary); sl.setContentsMargins(24,20,24,20); sl.setSpacing(10)
        st = QLabel('ملخص تشغيل HR اليوم'); st.setObjectName('summaryTitle'); st.setAlignment(Qt.AlignRight)
        ss = QLabel(f"حضور اليوم {self._metrics['attendance_today']} • غياب {self._metrics['absent_today']} • تنبيهات {self._metrics['alerts']}"); ss.setObjectName('summarySub'); ss.setAlignment(Qt.AlignRight)
        chips = QHBoxLayout(); chips.setSpacing(10)
        for txt in [f"{int(self._metrics['payroll']):,} رواتب", f"{int(self._metrics['advances'])} سلف", f"{self._metrics['alerts']} تنبيهات"]:
            b=QPushButton(txt); b.setObjectName('heroChip'); chips.addWidget(b)
        top_summary = QHBoxLayout(); top_summary.setSpacing(14)
        summary_gauge = RingGauge(max(10, 100 - min(80, self._metrics['alerts_rate'])), 'جاهزية التشغيل', 'طاقم يعمل بكفاءة عالية', '#70D6FF', compact=True)
        text_col = QVBoxLayout(); text_col.addWidget(st); text_col.addWidget(ss); text_col.addLayout(chips); text_col.addStretch(1)
        top_summary.addWidget(summary_gauge,0); top_summary.addLayout(text_col,1)
        sl.addLayout(top_summary)

        hero = QFrame(); hero.setObjectName('hero'); hero.setMinimumHeight(198)
        hl = QVBoxLayout(hero); hl.setContentsMargins(28,24,28,24); hl.setSpacing(10)
        hello = QLabel((self._page_settings or {}).get('hero_greeting') or f"👋 صباح الخير {(self._page_settings or {}).get('display_name') or getattr(self.user,'username','admin')}"); hello.setObjectName('hello')
        msg = QLabel((self._page_settings or {}).get('hero_message') or 'لوحة افتتاحية ذكية تساعدك على متابعة مؤشرات HR اليومية بسرعة واحترافية.'); msg.setObjectName('heroMsg')
        pills = QHBoxLayout(); pills.setSpacing(10)
        for txt in [datetime.now().strftime('%Y-%m-%d'), datetime.now().strftime('%I:%M %p')]:
            p = QLabel(txt); p.setObjectName('pill'); pills.addWidget(p)
        pills.addStretch(1)
        hl.addWidget(hello,0,Qt.AlignRight); hl.addWidget(msg,0,Qt.AlignRight); hl.addLayout(pills)
        hero_row.addWidget(summary, 2)
        hero_row.addWidget(hero, 3)
        main.addLayout(hero_row)

        # KPI row
        stats = QHBoxLayout(); stats.setSpacing(16)
        stats.addWidget(StatCard('الموظفون النشطون', self._metrics['active_employees'], 'من إجمالي الموظفين العاملين', '#32D583'))
        stats.addWidget(StatCard('عدد الفروع', self._metrics['branches'], 'الفروع النشطة حاليًا', '#F59E0B'))
        stats.addWidget(StatCard('تنبيهات الوثائق', self._metrics['alerts'], 'متاحة خلال 30 يوم', '#EF4444'))
        stats.addWidget(StatCard('إجمالي آخر رواتب', f"{int(self._metrics['payroll']):,}", 'زيادة 8% عن الشهر الماضي', '#7C6BFF'))
        main.addLayout(stats)

        # content grid
        grid = QGridLayout(); grid.setSpacing(16)
        grid.setColumnStretch(0, 4)
        grid.setColumnStretch(1, 4)
        grid.setColumnStretch(2, 3)

        metrics_panel = QFrame(); metrics_panel.setObjectName('panel')
        mpl = QVBoxLayout(metrics_panel); mpl.setContentsMargins(18,18,18,18); mpl.setSpacing(10)
        title_metrics = QLabel('مؤشرات HR سريعة'); title_metrics.setObjectName('panelTitleSmall')
        rings = QHBoxLayout(); rings.setSpacing(10)
        rings.addWidget(RingGauge(max(5,100-self._metrics['alerts_rate']), 'زيادة مرتبات', 'كفاءة إدارة تكلفة الرواتب', '#61E4C5', compact=True),1)
        rings.addWidget(RingGauge(self._metrics['insured_rate'], 'نسبة غياب', 'من إجمالي العاملين', '#7EA7FF', compact=True),1)
        rings.addWidget(RingGauge(max(0,self._metrics['attendance_rate']//3), 'نسبة تأخر', 'من إجمالي العاملين', '#9B8CFF', compact=True),1)
        mpl.addWidget(title_metrics,0,Qt.AlignRight); mpl.addLayout(rings)
        grid.addWidget(metrics_panel,0,0,1,1)

        cal_panel = QFrame(); cal_panel.setObjectName('panel')
        cp = QVBoxLayout(cal_panel); cp.setContentsMargins(18,18,18,18); cp.setSpacing(10)
        cal_title = QLabel('التقويم'); cal_title.setObjectName('panelTitleSmall')
        self.calendar = QCalendarWidget(); self.calendar.setGridVisible(False); self.calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader); self.calendar.setNavigationBarVisible(True)
        cp.addWidget(cal_title,0,Qt.AlignRight); cp.addWidget(self.calendar)
        grid.addWidget(cal_panel,0,1,1,1)

        alerts_panel = QFrame(); alerts_panel.setObjectName('panel')
        ap = QVBoxLayout(alerts_panel); ap.setContentsMargins(18,18,18,18); ap.setSpacing(10)
        at = QHBoxLayout(); title_alerts = QLabel('آخر التنبيهات'); title_alerts.setObjectName('panelTitleSmall'); showall = QPushButton('عرض الكل'); showall.setObjectName('ghostBtn'); at.addWidget(showall); at.addStretch(1); at.addWidget(title_alerts)
        ap.addLayout(at)
        colors = ['#EF4444','#F59E0B','#7C6BFF']
        for i,item in enumerate(self._metrics['urgent_items'][:3]):
            title=f"{item.get('kind','تنبيه')} - {item.get('name','-')}"
            days=item.get('days_left',0)
            subtitle=(f"تنتهي خلال {int(days)} أيام" if isinstance(days,(int,float)) and days>0 else ('تنتهي اليوم' if days==0 else 'منتهية'))
            ap.addWidget(AlertCard(title, subtitle, colors[i%3]))
        ap.addStretch(1)
        grid.addWidget(alerts_panel,0,2,1,1)

        quick_panel = QFrame(); quick_panel.setObjectName('panel')
        qpl = QVBoxLayout(quick_panel); qpl.setContentsMargins(18,18,18,18); qpl.setSpacing(12)
        qt = QLabel('اختصارات سريعة'); qt.setObjectName('panelTitleSmall')
        qgrid = QGridLayout(); qgrid.setSpacing(12)
        action_data = [
            ('الموظفون', 'إدارة بيانات الموظفين', 'employees'),
            ('المرتبات', 'حساب وصرف الرواتب', 'payroll'),
            ('السلف', 'إدارة السلف والمستحقات', 'advances'),
            ('الحضور', 'إدارة الحضور', 'attendance'),
            ('التقارير', 'تقارير شاملة وتحليلات', 'dashboard'),
            ('الفروع', 'الفروع', 'dashboard'),
        ]
        for idx,(t,s,target) in enumerate(action_data):
            card = ActionCard(t,s,target=target); card.clicked.connect(lambda _=False, key=target: self._accept_and_route(key)); qgrid.addWidget(card,0,idx)
        qpl.addWidget(qt,0,Qt.AlignRight); qpl.addLayout(qgrid)
        grid.addWidget(quick_panel,1,0,1,2)

        summary_panel = QFrame(); summary_panel.setObjectName('panel')
        spl = QVBoxLayout(summary_panel); spl.setContentsMargins(18,18,18,18); spl.setSpacing(8)
        spt = QLabel('نظرة سريعة'); spt.setObjectName('panelTitleSmall')
        spl.addWidget(spt,0,Qt.AlignRight)
        for txt,val in [('الموظفون', self._metrics['active_employees']),('الفروع', self._metrics['branches']),('التنبيهات', self._metrics['alerts']),('اليوم', datetime.now().strftime('%Y-%m-%d'))]:
            r=QHBoxLayout(); a=QLabel(str(val)); a.setObjectName('sideStatVal'); b=QLabel(txt); b.setObjectName('sideStat'); r.addWidget(a); r.addStretch(1); r.addWidget(b); spl.addLayout(r)
        spl.addStretch(1)
        grid.addWidget(summary_panel,1,2,1,1)

        main.addLayout(grid,1)
        foot = QLabel('© 2026 HR System Pro. All rights reserved.'); foot.setObjectName('footer'); foot.setAlignment(Qt.AlignCenter)
        main.addWidget(foot)

        root.addLayout(main,1)

    def _accept_and_route(self, target: str):
        self._quick_target = target
        self.accept()

    def _start_clock(self):
        self._tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def _tick(self):
        now = datetime.now()
        self.clock_label.setText(now.strftime("%Y-%m-%d  %I:%M:%S %p"))
        self._sync_window_buttons()

    def _toggle_window_state(self):
        try:
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
        finally:
            self._sync_window_buttons()

    def _sync_window_buttons(self):
        try:
            if hasattr(self, 'win_max_btn'):
                self.win_max_btn.setText('❐' if self.isMaximized() else '▢')
                self.win_max_btn.setToolTip('استعادة' if self.isMaximized() else 'تكبير')
        except Exception:
            pass

    
    def _apply_dark_a(self):
            self._theme = "dark"
            self.setStyleSheet("""
            QDialog { background: #09111E; }
            QFrame#sidebar, QFrame#top, QFrame#panel, QFrame#hero, QFrame#summaryHero, QFrame#brandCard, QFrame#promoCard {
                background: #0F172A;
                border: 1px solid #1E293B;
                border-radius: 24px;
            }
            QFrame#hero {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #111C34, stop:1 #1B1A4A);
                border: 1px solid #2C3370;
            }
            QFrame#summaryHero {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #6D3DF5, stop:1 #55A8FF);
                border: 1px solid #8DA2FF;
            }
            QFrame#promoCard { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #131F3D, stop:1 #1C1533); }
            QLabel { color: #F8FAFC; background: transparent; }
            QLabel#brandIcon { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8B5CF6, stop:1 #3B82F6); border-radius:21px; font-size:22px; font-weight:800; }
            QLabel#logo { font-size: 26px; font-weight: 800; }
            QLabel#sublogo { font-size: 13px; color: #94A3B8; }
            QPushButton#navBtn { background: transparent; border: 1px solid transparent; color:#E5E7EB; border-radius: 16px; padding: 12px 14px; text-align:right; font-size:15px; font-weight:700; }
            QPushButton#navBtn:hover { background:#111C34; border-color:#263654; }
            QPushButton#navBtn[active="true"] { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8B5CF6, stop:1 #5DA8FF); color:white; }
            QPushButton { background: #162239; color: white; border: 1px solid #253452; border-radius: 14px; padding: 9px 14px; font-weight: 700; }
            QPushButton:hover { border-color: #7C6BFF; }
            QPushButton#winBtn { background: rgba(255,255,255,0.03); border: 1px solid #2A3A5C; border-radius: 12px; color: #E2E8F0; font-size: 14px; font-weight: 800; padding: 0px; }
            QPushButton#winBtn:hover { background: rgba(255,255,255,0.08); border-color: #7C6BFF; }
            QPushButton#winCloseBtn { background: rgba(239,68,68,0.10); border: 1px solid #5B2330; border-radius: 12px; color: #FECACA; font-size: 14px; font-weight: 800; padding: 0px; }
            QPushButton#winCloseBtn:hover { background: #EF4444; color: white; border-color: #EF4444; }
            QPushButton#primary, QPushButton#enter { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8B5CF6, stop:1 #3B82F6); border-color:#7B8CFF; }
            QPushButton#ghostBtn { background:#111C34; color:#A5B4FC; }
            QPushButton#heroChip { background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.18); min-height:42px; }
            QLineEdit { background: #0F172A; color: white; border: 1px solid #23314A; border-radius: 16px; padding: 10px 14px; font-size: 14px; }
            QLabel#clock { color: #C7D2FE; font-size: 13px; font-weight: 600; }
            QLabel#user { color: white; font-size: 18px; font-weight: 800; }
            QLabel#userSub { color: #CBD5E1; font-size: 12px; }
            QLabel#avatar { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8B5CF6, stop:1 #3B82F6); border-radius:21px; font-size:20px; font-weight:800; }
            QLabel#hello { font-size: 40px; font-weight: 900; color: white; }
            QLabel#heroMsg { font-size: 15px; color: #D5D9EA; }
            QLabel#pill { background: rgba(255,255,255,0.08); color: #ECEFFF; padding: 8px 14px; border-radius: 13px; }
            QLabel#summaryTitle { font-size: 22px; font-weight: 800; color: white; }
            QLabel#summarySub { font-size: 14px; color: #F1F5F9; }
            QLabel#panelTitleSmall { font-size: 18px; font-weight: 800; color: white; margin-bottom: 6px; }
            QLabel#alertTitle { font-size: 14px; font-weight:700; color:white; }
            QLabel#alertSub { font-size: 12px; color:#94A3B8; }
            QFrame#alertCard { background:#111827; border:1px solid #1F2A44; border-radius:18px; }
            QLabel#quickStat, QLabel#sideStat { color: #D9DEF3; font-size: 13px; }
            QLabel#sideStatVal { color:#F8FAFC; font-size:16px; font-weight:700; }
            QLabel#promoTitle { font-size:22px; font-weight:800; color:#FDE68A; }
            QLabel#promoSub { font-size:13px; color:#E2E8F0; }
            QLabel#footer { color:#64748B; font-size:12px; padding:8px; }
            QCalendarWidget QWidget { alternate-background-color: #0F172A; background: #0F172A; color: white; }
            QCalendarWidget QToolButton { color: white; font-size: 14px; }
            QCalendarWidget QMenu { background: #0F172A; color: white; }
            QCalendarWidget QAbstractItemView:enabled { color: white; background-color: #0F172A; selection-background-color: #7C6BFF; selection-color: white; }
            """)

    def _apply_dark_b(self):
            self._theme = "dark"
            self.setStyleSheet("""
            QDialog { background: #081120; }
            QFrame#sidebar { background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #0B1430, stop:1 #0A1124); border: 1px solid #1C2B4D; border-radius: 28px; }
            QFrame#top, QFrame#panel, QFrame#hero, QFrame#summaryHero, QFrame#brandCard, QFrame#promoCard {
                background: #0D1730;
                border: 1px solid #1C2B4D;
                border-radius: 24px;
            }
            QFrame#hero {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #101B39, stop:0.55 #161D4A, stop:1 #11162F);
                border: 1px solid #2E3D76;
            }
            QFrame#summaryHero {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #A855F7, stop:1 #F472B6);
                border: 1px solid #E9A8E8;
            }
            QFrame#promoCard { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #171B4F, stop:1 #111936); }
            QLabel { color: #F8FAFC; background: transparent; }
            QLabel#brandIcon { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #A855F7, stop:1 #6EA8FF); border-radius:21px; font-size:22px; font-weight:800; }
            QLabel#logo { font-size: 26px; font-weight: 800; }
            QLabel#sublogo { font-size: 13px; color: #93A4C8; }
            QPushButton#navBtn { background: transparent; border: 1px solid transparent; color:#E5E7EB; border-radius: 16px; padding: 12px 14px; text-align:right; font-size:15px; font-weight:700; }
            QPushButton#navBtn:hover { background:#131F43; border-color:#284074; }
            QPushButton#navBtn[active="true"] { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8B5CF6, stop:1 #60A5FA); color:white; }
            QPushButton { background: #121E3C; color: white; border: 1px solid #253B66; border-radius: 14px; padding: 9px 14px; font-weight: 700; }
            QPushButton:hover { border-color: #A78BFA; }
            QPushButton#primary, QPushButton#enter { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8B5CF6, stop:1 #60A5FA); border-color:#9CB5FF; }
            QPushButton#ghostBtn { background:#101B39; color:#C4B5FD; }
            QPushButton#heroChip { background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.22); min-height:42px; }
            QLineEdit { background: #0F172A; color: white; border: 1px solid #233B69; border-radius: 16px; padding: 10px 14px; font-size: 14px; }
            QLabel#clock { color: #C7D2FE; font-size: 13px; font-weight: 600; }
            QLabel#user { color: white; font-size: 18px; font-weight: 800; }
            QLabel#userSub { color: #CBD5E1; font-size: 12px; }
            QLabel#avatar { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8B5CF6, stop:1 #3B82F6); border-radius:21px; font-size:20px; font-weight:800; }
            QLabel#hello { font-size: 40px; font-weight: 900; color: white; }
            QLabel#heroMsg { font-size: 15px; color: #D5D9EA; }
            QLabel#pill { background: rgba(255,255,255,0.10); color: #ECEFFF; padding: 8px 14px; border-radius: 13px; }
            QLabel#summaryTitle { font-size: 22px; font-weight: 800; color: white; }
            QLabel#summarySub { font-size: 14px; color: #FDF2F8; }
            QLabel#panelTitleSmall { font-size: 18px; font-weight: 800; color: #F8FAFC; margin-bottom: 6px; }
            QLabel#alertTitle { font-size: 14px; font-weight: 700; color: #F8FAFC; }
            QLabel#alertSub { font-size: 12px; color: #AEBAD6; }
            QFrame#alertCard { background: #101C38; border: 1px solid #203053; border-radius: 18px; }
            QCalendarWidget QWidget { alternate-background-color:#0D1730; background:#0D1730; color:white; }
            QCalendarWidget QToolButton { color:white; background:transparent; border:none; font-size:14px; font-weight:700; }
            QCalendarWidget QMenu { background:#0F172A; color:white; }
            QCalendarWidget QSpinBox { background:#111C34; color:white; selection-background-color:#8B5CF6; }
            QCalendarWidget QAbstractItemView:enabled { color:#E5E7EB; selection-background-color:#8B5CF6; selection-color:white; background:#0D1730; }
            QTableWidget { background:#0D1730; color:white; border:1px solid #1E293B; border-radius:16px; gridline-color:#22304B; }
            QHeaderView::section { background:#111C34; color:white; border:none; padding:8px; }
            """)

    def _apply_light_a(self):
            self._theme = "light"
            self.setStyleSheet("""
            QDialog { background: #F3F7FF; }
            QFrame#sidebar {
                background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:1 #F7FAFF);
                border: 1px solid #E3EBF8;
                border-radius: 28px;
            }
            QFrame#top, QFrame#panel, QFrame#hero, QFrame#summaryHero, QFrame#brandCard, QFrame#promoCard {
                background: white;
                border: 1px solid #E2E8F0;
                border-radius: 24px;
            }
            QFrame#hero {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFFFFF, stop:0.55 #F6F8FF, stop:1 #EEF4FF);
                border: 1px solid #E2E8F0;
            }
            QFrame#summaryHero {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #C4B5FD, stop:1 #93C5FD);
                border: 1px solid #D8D9FF;
            }
            QFrame#promoCard {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFFFFF, stop:1 #F5F3FF);
                border: 1px solid #E9E5FF;
            }
            QLabel { color:#0F172A; background:transparent; }
            QLabel#brandIcon {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #A78BFA, stop:1 #60A5FA);
                border-radius:21px; font-size:22px; font-weight:800; color:white;
            }
            QLabel#logo { font-size:26px; font-weight:800; color:#1E293B; }
            QLabel#sublogo { font-size:13px; color:#64748B; }
            QPushButton#navBtn {
                background: transparent; border:1px solid transparent; color:#334155;
                border-radius:16px; padding:12px 14px; text-align:right; font-size:15px; font-weight:700;
            }
            QPushButton#navBtn:hover { background:#F8FAFC; border-color:#DBEAFE; }
            QPushButton#navBtn[active="true"] {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #C4B5FD, stop:1 #93C5FD);
                color:#1E3A8A;
            }
            QPushButton {
                background:#F8FAFC; color:#0F172A; border:1px solid #E2E8F0;
                border-radius:14px; padding:9px 14px; font-weight:700;
            }
            QPushButton:hover { border-color:#BFD3FF; background:#FFFFFF; }
            QPushButton#primary, QPushButton#enter {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #A78BFA, stop:1 #60A5FA);
                color:white;
            }
            QPushButton#ghostBtn { color:#3B82F6; }
            QPushButton#heroChip {
                background: rgba(255,255,255,0.55);
                border: 1px solid rgba(219,234,254,0.95);
                min-height:42px; color:#1E3A8A;
            }
            QLineEdit {
                background:white; color:#0F172A; border:1px solid #D8E0EF;
                border-radius:16px; padding:10px 14px; font-size:14px;
            }
            QLabel#clock { color:#475569; font-size:13px; font-weight:600; }
            QLabel#user { color:#0F172A; font-size:18px; font-weight:800; }
            QLabel#userSub { color:#64748B; font-size:12px; }
            QLabel#avatar {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #A78BFA, stop:1 #60A5FA);
                border-radius:21px; color:white; font-size:20px; font-weight:800;
            }
            QLabel#hello { font-size:40px; font-weight:900; color:#334AA5; }
            QLabel#heroMsg { font-size:15px; color:#334155; }
            QLabel#pill {
                background:#F1F5F9; color:#334155; padding:8px 14px; border-radius:13px;
                border:1px solid #E2E8F0;
            }
            QLabel#summaryTitle { font-size:22px; font-weight:800; color:white; }
            QLabel#summarySub { font-size:14px; color:#EFF6FF; }
            QLabel#panelTitleSmall { font-size:18px; font-weight:800; color:#1E293B; margin-bottom:6px; }
            QLabel#alertTitle { font-size:14px; font-weight:700; color:#1E293B; }
            QLabel#alertSub { font-size:12px; color:#64748B; }
            QFrame#alertCard { background:#F8FAFC; border:1px solid #E2E8F0; border-radius:18px; }
            QCalendarWidget QWidget { alternate-background-color:#FFFFFF; background:#FFFFFF; color:#0F172A; }
            QCalendarWidget QToolButton { color:#1E293B; background:transparent; border:none; font-size:14px; font-weight:700; }
            QCalendarWidget QMenu { background:white; color:#0F172A; }
            QCalendarWidget QSpinBox { background:#F8FAFC; color:#0F172A; selection-background-color:#A78BFA; }
            QCalendarWidget QAbstractItemView:enabled { color:#334155; selection-background-color:#A78BFA; selection-color:white; background:white; }
            QTableWidget {
                background:white; color:#0F172A; border:1px solid #E2E8F0; border-radius:16px; gridline-color:#E8EEF8;
            }
            QHeaderView::section { background:#F8FAFC; color:#0F172A; border:none; padding:8px; }
            """)

    def _apply_light_b(self):
            self._theme = "light"
            self.setStyleSheet("""
            QDialog { background: #F6F8FC; }
            QFrame#sidebar {
                background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:1 #F1F5FF);
                border: 1px solid #E4EAF6;
                border-radius: 28px;
            }
            QFrame#top, QFrame#panel, QFrame#hero, QFrame#summaryHero, QFrame#brandCard, QFrame#promoCard {
                background: white;
                border: 1px solid #E6ECF7;
                border-radius: 24px;
            }
            QFrame#hero {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFFFFF, stop:0.35 #FAFAFF, stop:1 #F3F6FF);
                border: 1px solid #E6ECF7;
            }
            QFrame#summaryHero {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #D8B4FE, stop:1 #93C5FD);
                border: 1px solid #DDD6FE;
            }
            QFrame#promoCard {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFFFFF, stop:1 #F8F5FF);
                border: 1px solid #EFE7FF;
            }
            QLabel { color:#111827; background:transparent; }
            QLabel#brandIcon {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8B5CF6, stop:1 #60A5FA);
                border-radius:21px; font-size:22px; font-weight:800; color:white;
            }
            QLabel#logo { font-size:26px; font-weight:800; color:#1F2A44; }
            QLabel#sublogo { font-size:13px; color:#6B7280; }
            QPushButton#navBtn {
                background: transparent; border:1px solid transparent; color:#334155;
                border-radius:16px; padding:12px 14px; text-align:right; font-size:15px; font-weight:700;
            }
            QPushButton#navBtn:hover { background:#F8FAFC; border-color:#E5E7EB; }
            QPushButton#navBtn[active="true"] {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #C4B5FD, stop:1 #93C5FD);
                color:#1E3A8A;
            }
            QPushButton {
                background:#FFFFFF; color:#111827; border:1px solid #E5EAF4;
                border-radius:14px; padding:9px 14px; font-weight:700;
            }
            QPushButton:hover { border-color:#C7D2FE; background:#F8FBFF; }
            QPushButton#primary, QPushButton#enter {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8B5CF6, stop:1 #60A5FA);
                color:white;
            }
            QPushButton#ghostBtn { color:#6366F1; background:#F8FAFC; }
            QPushButton#heroChip {
                background: rgba(255,255,255,0.72);
                border: 1px solid #E2E8F0;
                min-height:42px; color:#334155;
            }
            QLineEdit {
                background:white; color:#111827; border:1px solid #DCE4F0;
                border-radius:16px; padding:10px 14px; font-size:14px;
            }
            QLabel#clock { color:#64748B; font-size:13px; font-weight:600; }
            QLabel#user { color:#111827; font-size:18px; font-weight:800; }
            QLabel#userSub { color:#6B7280; font-size:12px; }
            QLabel#avatar {
                background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8B5CF6, stop:1 #60A5FA);
                border-radius:21px; color:white; font-size:20px; font-weight:800;
            }
            QLabel#hello { font-size:40px; font-weight:900; color:#4F46E5; }
            QLabel#heroMsg { font-size:15px; color:#475569; }
            QLabel#pill {
                background:#F8FAFC; color:#475569; padding:8px 14px; border-radius:13px;
                border:1px solid #E5E7EB;
            }
            QLabel#summaryTitle { font-size:22px; font-weight:800; color:white; }
            QLabel#summarySub { font-size:14px; color:#F8FAFC; }
            QLabel#panelTitleSmall { font-size:18px; font-weight:800; color:#111827; margin-bottom:6px; }
            QLabel#alertTitle { font-size:14px; font-weight:700; color:#111827; }
            QLabel#alertSub { font-size:12px; color:#64748B; }
            QFrame#alertCard { background:#FFFFFF; border:1px solid #E6ECF7; border-radius:18px; }
            QCalendarWidget QWidget { alternate-background-color:#FFFFFF; background:#FFFFFF; color:#111827; }
            QCalendarWidget QToolButton { color:#1F2937; background:transparent; border:none; font-size:14px; font-weight:700; }
            QCalendarWidget QMenu { background:white; color:#111827; }
            QCalendarWidget QSpinBox { background:#F8FAFC; color:#111827; selection-background-color:#8B5CF6; }
            QCalendarWidget QAbstractItemView:enabled { color:#334155; selection-background-color:#8B5CF6; selection-color:white; background:white; }
            QTableWidget {
                background:white; color:#111827; border:1px solid #E6ECF7; border-radius:16px; gridline-color:#EEF2F7;
            }
            QHeaderView::section { background:#F8FAFC; color:#111827; border:none; padding:8px; }
            """)

    def _apply_rotating_theme(self):
        try:
            state_path = Path(__file__).resolve().parent / ".welcome_theme_rotation.json"
            order = ["dark_a", "dark_b", "light_a", "light_b"]
            idx = 0
            if state_path.exists():
                try:
                    data = json.loads(state_path.read_text(encoding="utf-8"))
                    idx = (int(data.get("idx", -1)) + 1) % len(order)
                except Exception:
                    idx = 0
            state_path.write_text(json.dumps({"idx": idx}, ensure_ascii=False), encoding="utf-8")
            choice = order[idx]
            if choice == "dark_a":
                self._apply_dark_a()
            elif choice == "dark_b":
                self._apply_dark_b()
            elif choice == "light_a":
                self._apply_light_a()
            else:
                self._apply_light_b()
        except Exception:
            self._apply_dark_a()

    def _apply_dark(self):
        self._apply_dark_b()

    def _apply_light(self):
        self._apply_light_b()
