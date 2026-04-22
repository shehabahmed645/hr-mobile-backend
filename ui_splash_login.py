from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QRectF, QSettings
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsBlurEffect,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sqlalchemy import select

from models import User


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



def resource_path(relative: str) -> str:
    """Return an absolute path to a resource (works in dev + PyInstaller)."""
    try:
        base = getattr(sys, "_MEIPASS")  # type: ignore[attr-defined]
        return str(Path(base) / relative)
    except Exception:
        return str(Path(__file__).resolve().parent / relative)


class StartupSplashDialog(QDialog):
    """Lightweight animated splash shown before the login dialog."""

    def __init__(self, parent=None, duration_ms: int = 900):
        super().__init__(parent)
        self._phase = 0.0
        self._duration_ms = max(550, int(duration_ms))
        self._logo = self._load_logo()

        self.setObjectName("startupSplash")
        self.setModal(True)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(900, 520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(0)

        self.card = QFrame()
        self.card.setObjectName("splashCard")
        lay.addWidget(self.card)

        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(40, 36, 40, 34)
        card_lay.setSpacing(10)

        card_lay.addSpacing(34)
        self.logo_lbl = QLabel()
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        if not self._logo.isNull():
            self.logo_lbl.setPixmap(self._logo.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        card_lay.addWidget(self.logo_lbl, 0, Qt.AlignCenter)

        self.title_lbl = QLabel("HR System Pro")
        self.title_lbl.setObjectName("splashTitle")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(self.title_lbl)

        self.sub_lbl = QLabel("تهيئة النظام وفتح واجهة الدخول")
        self.sub_lbl.setObjectName("splashSub")
        self.sub_lbl.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(self.sub_lbl)
        card_lay.addSpacing(18)

        self.progress_text = QLabel("جاري التحميل...")
        self.progress_text.setObjectName("splashProgressText")
        self.progress_text.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(self.progress_text)

        self.progress_track = QFrame()
        self.progress_track.setObjectName("progressTrack")
        track_lay = QVBoxLayout(self.progress_track)
        track_lay.setContentsMargins(0, 0, 0, 0)
        self.progress_fill = QFrame()
        self.progress_fill.setObjectName("progressFill")
        self.progress_fill.setMaximumWidth(0)
        track_lay.addWidget(self.progress_fill)
        card_lay.addSpacing(8)
        card_lay.addWidget(self.progress_track)
        card_lay.addStretch(1)

        self.setStyleSheet(
            """
            QDialog#startupSplash { background: transparent; }
            QFrame#splashCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(229,236,248,245),
                    stop:0.45 rgba(216,228,248,238),
                    stop:1 rgba(236,243,255,242));
                border: 1px solid rgba(255,255,255,170);
                border-radius: 28px;
            }
            QLabel#splashTitle {
                color: #24406B;
                font-size: 28px;
                font-weight: 700;
                letter-spacing: 0.4px;
            }
            QLabel#splashSub {
                color: #5C6E91;
                font-size: 13px;
            }
            QLabel#splashProgressText {
                color: #49648E;
                font-size: 12px;
                font-weight: 600;
            }
            QFrame#progressTrack {
                background: rgba(255,255,255,150);
                border: 1px solid rgba(255,255,255,170);
                border-radius: 8px;
                min-height: 10px;
                max-height: 10px;
            }
            QFrame#progressFill {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #75A9FF,
                    stop:1 #95D7FF);
                border-radius: 8px;
                min-height: 10px;
                max-height: 10px;
            }
            """
        )

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)
        QTimer.singleShot(self._duration_ms, self.accept)

    def _load_logo(self) -> QPixmap:
        for rel in [os.path.join("assets", "sawah_group.png"), os.path.join("assets", "logo.png"), os.path.join("assets", "icon.png")]:
            pm = QPixmap(resource_path(rel))
            if not pm.isNull():
                return pm
        return QPixmap()

    def showEvent(self, event):
        super().showEvent(event)
        try:
            target = _startup_target_geometry(scale_w=0.92, scale_h=0.90, min_w=1180, min_h=760, max_w=1500, max_h=920)
            if target:
                x, y, _, _ = target
                self.move(x, y)
        except Exception:
            pass

    def _tick(self):
        self._phase += 0.04
        fill_target = int(((math.sin(self._phase * 0.85) + 1) / 2) * (self.progress_track.width() - 2))
        self.progress_fill.setMaximumWidth(max(22, fill_target))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(238, 244, 252, 138))

        card_rect = self.card.geometry().adjusted(14, 12, -14, -12)
        center = card_rect.center()

        # Soft background blobs.
        for dx, dy, radius, alpha in [(-250, 120, 140, 44), (220, 140, 120, 36), (0, -160, 150, 30), (-330, -80, 90, 28)]:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(158, 182, 228, alpha))
            painter.drawEllipse(center.x() + dx - radius // 2, center.y() + dy - radius // 2, radius, radius)

        # Orbit rings.
        for rx, ry, alpha in [(170, 88, 70), (230, 118, 48)]:
            pen = QPen(QColor(255, 255, 255, alpha), 1.4)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QRectF(center.x() - rx, center.y() - ry, rx * 2, ry * 2))

        # Orbiting dots.
        for idx, (rx, ry, speed, size, color) in enumerate([
            (170, 88, 1.0, 5.5, QColor("#9BC2FF")),
            (230, 118, -0.7, 4.5, QColor("#FFFFFF")),
            (170, 88, 1.35, 4.0, QColor("#B7EBFF")),
            (230, 118, -1.15, 6.0, QColor("#DDEBFF")),
            (200, 103, 0.88, 3.8, QColor("#EAF5FF")),
        ]):
            ang = self._phase * speed + (idx * 1.26)
            x = center.x() + math.cos(ang) * rx
            y = center.y() + math.sin(ang) * ry
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(x - size / 2, y - size / 2, size, size))

        super().paintEvent(event)



def _load_login_control_settings(session_factory):
    data = {
        "mode": "full",
        "fixed_username": "admin",
        "allow_legacy_admin": True,
        "allow_remember_username": True,
    }
    try:
        from models import AppSetting
        with session_factory() as s:
            def _get(key, default=""):
                row = s.get(AppSetting, key)
                return (row.value if row else default) or default
            data["mode"] = _get("login_mode", "full")
            data["fixed_username"] = _get("login_fixed_username", "admin")
            data["allow_legacy_admin"] = str(_get("login_allow_legacy_admin", "1")).strip() in {"1", "true", "True"}
            data["allow_remember_username"] = str(_get("login_allow_remember_username", "1")).strip() in {"1", "true", "True"}
    except Exception:
        pass
    return data

class SplashLoginDialog(QDialog):
    """Glass-style login dialog shown after the splash screen."""

    def __init__(self, session_factory, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user: User | None = None
        self._phase = 0.0
        self._pm_original: QPixmap | None = None
        self.settings = QSettings("Sawah", "HRSystemPro")

        self.setWindowTitle("تسجيل الدخول")
        self.setModal(True)
        target = _startup_target_geometry(scale_w=0.92, scale_h=0.90, min_w=1180, min_h=760, max_w=1500, max_h=920)
        if target:
            x, y, w, h = target
            self.resize(w, h)
            self.move(x, y)

        self.bg = QLabel(self)
        self.bg.setObjectName("loginBg")
        self.bg.setAlignment(Qt.AlignCenter)
        self._set_bg_pixmap()

        self.glass_card = QFrame(self)
        self.glass_card.setObjectName("loginCard")
        self.glass_card.setAttribute(Qt.WA_StyledBackground, True)

        # Apply blur to the background only, not the login card contents.
        self.bg_blur = QGraphicsBlurEffect(self.bg)
        self.bg_blur.setBlurRadius(18)
        self.bg.setGraphicsEffect(self.bg_blur)

        card_lay = QVBoxLayout(self.glass_card)
        card_lay.setContentsMargins(46, 34, 46, 30)
        card_lay.setSpacing(12)

        brand = QLabel("HR SYSTEM PRO")
        brand.setObjectName("loginBrand")
        brand.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(brand)

        title = QLabel("تسجيل الدخول")
        title.setObjectName("loginTitle")
        title.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(title)

        subtitle = QLabel("ادخل إلى النظام ببيانات المستخدم الحالية")
        subtitle.setObjectName("loginSubtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        card_lay.addWidget(subtitle)
        card_lay.addSpacing(8)

        self.txt_user = QLineEdit()
        self.txt_user.setObjectName("loginInput")
        self.txt_user.setPlaceholderText("اسم المستخدم")
        self.txt_user.setText("")

        self.txt_pass = QLineEdit()
        self.txt_pass.setObjectName("loginInput")
        self.txt_pass.setPlaceholderText("كلمة المرور")
        self.txt_pass.setEchoMode(QLineEdit.Password)

        self.chk_show = QCheckBox("إظهار كلمة المرور")
        self.chk_show.setObjectName("loginCheck")
        self.chk_show.toggled.connect(
            lambda v: self.txt_pass.setEchoMode(QLineEdit.Normal if v else QLineEdit.Password)
        )

        self.chk_remember = QCheckBox("تذكر اسم المستخدم")
        self.chk_remember.setObjectName("loginCheck")
        self.chk_skip_splash = QCheckBox("تخطي شاشة البدء لاحقًا")
        self.chk_skip_splash.setObjectName("loginCheck")

        row = QGridLayout()
        row.setHorizontalSpacing(10)
        row.setVerticalSpacing(8)
        row.addWidget(self.chk_show, 0, 0)
        row.addWidget(self.chk_remember, 0, 1)
        row.addWidget(self.chk_skip_splash, 1, 0, 1, 2)
        self.lbl_login_hint = QLabel("")
        self.lbl_login_hint.setObjectName("loginHint")
        row.addWidget(self.lbl_login_hint, 0, 2, 2, 1, Qt.AlignLeft | Qt.AlignVCenter)
        row.setColumnStretch(2, 1)

        btn_login = QPushButton("دخول")
        btn_login.setObjectName("primaryBtn")
        btn_login.clicked.connect(self._do_login)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setObjectName("ghostBtn")
        btn_cancel.clicked.connect(self.reject)

        btns = QHBoxLayout()
        btns.setSpacing(12)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_login)

        card_lay.addWidget(self.txt_user)
        card_lay.addWidget(self.txt_pass)
        card_lay.addLayout(row)
        card_lay.addSpacing(4)
        card_lay.addLayout(btns)

        # Apply login control settings from Settings tab
        self.login_ctrl = _load_login_control_settings(self.session_factory)
        try:
            remembered = str(self.settings.value("startup/remembered_username", "") or "").strip()
        except Exception:
            remembered = ""

        try:
            self.chk_remember.setChecked(bool(self.login_ctrl.get("allow_remember_username", True)))
            self.chk_remember.setEnabled(bool(self.login_ctrl.get("allow_remember_username", True)))
        except Exception:
            pass

        fixed_user = str(self.login_ctrl.get("fixed_username", "admin") or "admin").strip()
        mode = str(self.login_ctrl.get("mode", "full") or "full").strip()

        if mode == "fixed_user_password_only" and fixed_user:
            self.txt_user.setText(fixed_user)
            self.txt_user.setReadOnly(True)
            self.txt_user.setEnabled(False)
            self.chk_remember.setChecked(False)
            self.chk_remember.setEnabled(False)
            self.lbl_login_hint.setText("المستخدم المحدد: {} | اكتب كلمة المرور فقط".format(fixed_user))
        else:
            self.txt_user.setReadOnly(False)
            self.txt_user.setEnabled(True)
            if remembered and bool(self.login_ctrl.get("allow_remember_username", True)):
                self.txt_user.setText(remembered)
                self.chk_remember.setChecked(True)
            self.lbl_login_hint.setText(
                "الدخول الافتراضي القديم: {}"
                .format("مفعل (admin / 1234)" if bool(self.login_ctrl.get("allow_legacy_admin", True)) else "ملغي")
            )

        self.setStyleSheet(
            """
            QLabel#loginBrand {
                color: rgba(41, 72, 118, 0.78);
                font-size: 12px;
                font-weight: 700;
                letter-spacing: 2px;
            }
            QLabel#loginTitle {
                color: #1F3554;
                font-size: 28px;
                font-weight: 800;
            }
            QLabel#loginSubtitle {
                color: #677C9F;
                font-size: 12px;
            }
            QLabel#loginHint {
                color: #7D8EAD;
                font-size: 11px;
            }
            QFrame#loginCard {
                background: rgba(248, 252, 255, 0.72);
                border: 1px solid rgba(255,255,255,210);
                border-radius: 30px;
            }
            QLineEdit#loginInput {
                min-height: 50px;
                padding: 0 16px;
                border-radius: 18px;
                border: 1px solid rgba(255,255,255,225);
                background: rgba(255,255,255,215);
                color: #233A5A;
                font-size: 13px;
                selection-background-color: #8FB9FF;
            }
            QLineEdit#loginInput:focus {
                border: 1px solid #8AAFFF;
                background: rgba(255,255,255,220);
            }
            QCheckBox#loginCheck {
                color: #607491;
                font-size: 12px;
            }
            QPushButton#primaryBtn {
                min-height: 46px;
                min-width: 156px;
                border-radius: 22px;
                border: 1px solid #6F9EF7;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #76A6FF,
                    stop:1 #5CC6FF);
                color: white;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#primaryBtn:hover { background: #6FAEFF; }
            QPushButton#ghostBtn {
                min-height: 46px;
                min-width: 110px;
                border-radius: 22px;
                border: 1px solid rgba(117,138,180,120);
                background: rgba(255,255,255,170);
                color: #516783;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#ghostBtn:hover {
                background: rgba(255,255,255,205);
            }
            """
        )

        self._load_prefs()

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(22)

        self.txt_pass.returnPressed.connect(self._do_login)
        self.txt_user.setFocus()

    def _load_prefs(self):
        try:
            remembered_user = str(self.settings.value("startup/remembered_username", "") or "").strip()
            if remembered_user:
                self.txt_user.setText(remembered_user)
                self.chk_remember.setChecked(True)
            self.chk_skip_splash.setChecked(str(self.settings.value("startup/skip_splash", "0")) in {"1", "true", "True"})
        except Exception:
            pass

    def _save_prefs(self):
        try:
            allow_remember = bool(getattr(self, "login_ctrl", {}).get("allow_remember_username", True))
            if allow_remember and self.chk_remember.isChecked():
                self.settings.setValue("startup/remembered_username", (self.txt_user.text() or "").strip())
            else:
                self.settings.remove("startup/remembered_username")
            self.settings.setValue("startup/skip_splash", "1" if self.chk_skip_splash.isChecked() else "0")
            self.settings.sync()
        except Exception:
            pass

    @staticmethod
    def startup_pref_skip_splash() -> bool:
        try:
            s = QSettings("Sawah", "HRSystemPro")
            v = s.value("startup/skip_splash", "0")
            return str(v) in {"1", "true", "True"}
        except Exception:
            return False

    def _set_bg_pixmap(self):
        for rel in [
            os.path.join("assets", "login_bg.jpg"),
            os.path.join("assets", "login_bg.png"),
            os.path.join("assets", "splash.jpg"),
            os.path.join("assets", "splash.png"),
        ]:
            pm = QPixmap(resource_path(rel))
            if not pm.isNull():
                self._pm_original = pm
                self._refresh_bg()
                return
        self.bg.setText("HR SYSTEM PRO")

    def _refresh_bg(self):
        try:
            pm = self._pm_original
            if pm is None:
                return
            scaled = pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self.bg.setPixmap(scaled)
        except Exception:
            pass

    def _tick(self):
        self._phase += 0.03
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.bg.setGeometry(0, 0, self.width(), self.height())
        self._refresh_bg()
        card_w = min(700, max(520, int(self.width() * 0.39)))
        card_h = 390
        self.glass_card.setGeometry(
            (self.width() - card_w) // 2,
            (self.height() - card_h) // 2,
            card_w,
            card_h,
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(9, 24, 46, 62))
        painter.fillRect(self.rect(), QColor(232, 239, 250, 70))

        # drifting soft blobs around the login card
        center = self.glass_card.geometry().center()
        specs = [
            (-330, -150, 220, 48, 0.54),
            (300, 120, 170, 40, -0.46),
            (-120, 210, 180, 32, 0.39),
            (90, -230, 200, 28, -0.31),
        ]
        painter.setPen(Qt.NoPen)
        for dx, dy, radius, alpha, speed in specs:
            x = center.x() + dx + math.cos(self._phase * speed + radius) * 14
            y = center.y() + dy + math.sin(self._phase * speed + radius) * 12
            painter.setBrush(QColor(170, 190, 230, alpha))
            painter.drawEllipse(QRectF(x - radius / 2, y - radius / 2, radius, radius))

        super().paintEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def _do_login(self):
        u = (self.txt_user.text() or "").strip()
        p = self.txt_pass.text() or ""
        if str(getattr(self, "login_ctrl", {}).get("mode", "full")) == "fixed_user_password_only":
            u = str(getattr(self, "login_ctrl", {}).get("fixed_username", u) or u).strip()
        if not u or not p:
            QMessageBox.warning(self, "خطأ", "اكتب اسم المستخدم وكلمة المرور.")
            return

        allow_legacy = bool(getattr(self, "login_ctrl", {}).get("allow_legacy_admin", True))
        hardcoded_ok = allow_legacy and (u == "admin" and p == "1234")

        try:
            from db import hash_password, verify_password
            with self.session_factory() as s:
                user = s.execute(select(User).where(User.username == u, User.is_active == True)).scalar_one_or_none()

                if user and verify_password(p, user.password_hash):
                    self.user = user
                    self._save_prefs()
                    self.accept()
                    return

                if hardcoded_ok:
                    if user is None:
                        user = User(
                            username="admin",
                            password_hash=hash_password("1234"),
                            role="superadmin",
                            permissions_json="",
                            is_active=True,
                        )
                        s.add(user)
                        s.commit()
                        self.user = user
                        self._save_prefs()
                        self.accept()
                        return

                    if user.username == "admin":
                        user.password_hash = hash_password("1234")
                        s.commit()
                        self.user = user
                        self._save_prefs()
                        self.accept()
                        return

        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر تسجيل الدخول: {e}")
            return

        if hardcoded_ok:
            self._save_prefs()
            self.accept()
            return

        QMessageBox.warning(self, "خطأ", "بيانات الدخول غير صحيحة.")
