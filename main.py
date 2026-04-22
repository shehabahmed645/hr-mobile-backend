from __future__ import annotations

import sys
import os
import time
import warnings
from datetime import datetime
from pathlib import Path

from bootstrap_runtime import configure_runtime_paths

configure_runtime_paths(__file__)

os.environ.setdefault("QT_LOGGING_RULES", "qt.pyside.libpyside.warning=false")
warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*AA_EnableHighDpiScaling.*")
warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*AA_UseHighDpiPixmaps.*")

from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import Qt, QTimer, qInstallMessageHandler
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QFont, QIcon

from db import init_db
from services import refresh_runtime_branches
from ui_main import MainWindow, check_app_lock_or_prompt, apply_global_font_scale
from ui_splash_login import SplashLoginDialog, StartupSplashDialog
from welcome_hub_v3 import WelcomeHubDialog
from theme import STYLE_SHEET, ThemeHelper


class _FilteredStderr:
    def __init__(self, stream):
        self._stream = stream
    def write(self, data):
        try:
            msg = str(data or '')
            noisy = (
                ('Unable to set geometry' in msg and 'MainWindowClassWindow' in msg)
            )
            if noisy:
                return 0
        except Exception:
            pass
        return self._stream.write(data)
    def flush(self):
        try:
            return self._stream.flush()
        except Exception:
            return None

if not isinstance(sys.stderr, _FilteredStderr):
    sys.stderr = _FilteredStderr(sys.stderr)


def resource_path(relative: str) -> str:
    """Return an absolute path to a resource (works in dev + PyInstaller)."""
    try:
        base = getattr(sys, "_MEIPASS")  # type: ignore[attr-defined]
        return str(Path(base) / relative)
    except Exception:
        return str(Path(__file__).resolve().parent / relative)



def _run_deferred_startup_tasks(Session, main_window=None):
    try:
        refresh_runtime_branches(Session)
    except Exception:
        pass
    try:
        apply_global_font_scale(Session)
    except Exception:
        pass
    try:
        from db import ensure_admin_password_1234
        ensure_admin_password_1234(Session)
    except Exception:
        pass
    try:
        if main_window is not None:
            main_window.update()
    except Exception:
        pass


def _app_startup_log_path():
    try:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "startup_profile.log")
    except Exception:
        return "startup_profile.log"

def _app_startup_log(label: str, ms: float):
    try:
        with open(_app_startup_log_path(), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {label} | {ms:.1f} ms\n")
    except Exception:
        pass




def _qt_message_filter(mode, context, message):
    try:
        msg = str(message or '')
        noisy = (
            ('Unable to set geometry' in msg and 'MainWindowClassWindow' in msg)
        )
        if noisy:
            return
    except Exception:
        pass
    try:
        sys.__stderr__.write(str(message) + "\n")
    except Exception:
        pass

def main():
    _app_t0 = time.perf_counter()
    # High-DPI: نترك الافتراضي لتفادي تحذيرات Qt القديمة

    # App
    app = QApplication(sys.argv)
    try:
        qInstallMessageHandler(_qt_message_filter)
    except Exception:
        pass

    # --- Single instance + bring-to-front (Windows) ---
    SERVER_NAME = "HRApp_SINGLE_INSTANCE_V1"
    _active_widget = {"w": None}

    def _bring_to_front(widget):
        try:
            if widget is None:
                return
            widget.show()
            widget.raise_()
            widget.activateWindow()
        except Exception:
            pass

    # If another instance is running, tell it to raise and exit.
    try:
        sock = QLocalSocket()
        sock.connectToServer(SERVER_NAME)
        if sock.waitForConnected(200):
            try:
                sock.write(b"RAISE")
                sock.flush()
                sock.waitForBytesWritten(200)
            except Exception:
                pass
            return
    except Exception:
        pass

    # Start local server to receive raise requests.
    server = QLocalServer()
    try:
        # Clean up stale server name (after crash)
        QLocalServer.removeServer(SERVER_NAME)
    except Exception:
        pass
    try:
        server.listen(SERVER_NAME)
    except Exception:
        pass

    def _on_new_connection():
        try:
            c = server.nextPendingConnection()
            if c is None:
                return
            try:
                c.waitForReadyRead(200)
                _ = bytes(c.readAll())
            except Exception:
                pass
            # Defer bring-to-front to ensure current widget exists and event loop is alive.
            QTimer.singleShot(0, lambda: _bring_to_front(_active_widget.get("w")))
        except Exception:
            pass

    try:
        server.newConnection.connect(_on_new_connection)
    except Exception:
        pass

    # App icon (taskbar + window)
    try:
        app.setWindowIcon(QIcon(resource_path(os.path.join("assets", "icon.ico"))))
    except Exception:
        pass
    try:
        app.setFont(QFont("Arial", 12))
    except Exception:
        pass

    # Unified modern light theme (tables / inputs / buttons)
    try:
        app.setStyleSheet(STYLE_SHEET)
        app.installEventFilter(ThemeHelper(app))
    except Exception:
        pass

    # DB/session factory
    Session = init_db()
    _app_startup_log('app:init_db', (time.perf_counter()-_app_t0)*1000.0)

    # App Lock (if scheduled lock date has passed)
    if not check_app_lock_or_prompt(None):
        return

    # Startup splash (lightweight visual only)
    if not SplashLoginDialog.startup_pref_skip_splash():
        splash = StartupSplashDialog(duration_ms=750)
        _active_widget["w"] = splash
        if splash.exec() != QDialog.Accepted:
            return

    # Login (opening screen)
    login = SplashLoginDialog(Session)
    _app_startup_log('app:login_dialog_created', (time.perf_counter()-_app_t0)*1000.0)
    _active_widget["w"] = login
    # QDialog return codes are on QDialog (Accepted/Rejected), not on the instance.
    if login.exec() != QDialog.Accepted:
        return

    # Welcome hub before entering the main app
    hub = WelcomeHubDialog(Session, login.user)
    _active_widget["w"] = hub
    if hub.exec() != QDialog.Accepted:
        return
    startup_target = getattr(hub, "_quick_target", None)

    # Open the main window after successful login + welcome hub
    w = MainWindow(Session, current_user=login.user)
    _app_startup_log('app:mainwindow_created', (time.perf_counter()-_app_t0)*1000.0)
    _active_widget["w"] = w
    try:
        w.setUpdatesEnabled(False)
    except Exception:
        pass
    try:
        target = _startup_target_geometry(scale_w=0.92, scale_h=0.90, min_w=1180, min_h=760, max_w=1500, max_h=920)
        if target:
            x, y, tw, th = target
            try:
                w.setMinimumSize(1180, 760)
            except Exception:
                pass
            w.resize(tw, th)
            w.move(x, y)
        w.show()
    except Exception:
        w.show()
    try:
        QTimer.singleShot(0, lambda: w.setUpdatesEnabled(True))
    except Exception:
        pass
    _app_startup_log('app:mainwindow_shown', (time.perf_counter()-_app_t0)*1000.0)
    try:
        QTimer.singleShot(0, lambda: _run_deferred_startup_tasks(Session, w))
    except Exception:
        pass
    try:
        QTimer.singleShot(80, lambda: w.open_startup_section(startup_target))
    except Exception:
        pass
    QTimer.singleShot(0, lambda: _bring_to_front(w))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
# test
