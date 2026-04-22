# -*- coding: utf-8 -*-
"""Developer tools (safe, optional).

Features:
- Shows loaded plugins
- Opens important folders (backups, app folder)
- Reload plugins without restarting

This is intentionally lightweight and isolated so it can't break the main app.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QTabWidget, QTextEdit
)


def _open_folder(p: Path):
    try:
        p = Path(p)
        if os.name == "nt":
            os.startfile(str(p))  # type: ignore
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(p)])
    except Exception:
        pass


class DeveloperPanelDialog(QDialog):
    def __init__(self, main_window):
        super().__init__(main_window)
        self.mw = main_window
        self.setWindowTitle("Developer Mode")
        self.setMinimumSize(680, 420)
        self.setLayoutDirection(Qt.RightToLeft)

        lay = QVBoxLayout(self)

        info = QLabel(
            "لوحة المطور (Ctrl+Shift+D)\n"
            "- أي Plugin هنا اختياري: لو فيه خطأ مش هيكسر البرنامج.\n"
            "- تقدر تضيف ملفات .py داخل مجلد plugins علشان تزود وظائف بدون ما تبعتلي كل مرة."
        )
        info.setWordWrap(True)
        lay.addWidget(info)

        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # Plugins tab
        w_pl = QDialog()
        vpl = QVBoxLayout(w_pl)
        self.lst = QListWidget()
        vpl.addWidget(self.lst, 1)
        pl_btns = QHBoxLayout()
        self.btn_reload = QPushButton("إعادة تحميل Plugins")
        self.btn_open_plugins = QPushButton("فتح مجلد plugins")
        pl_btns.addWidget(self.btn_reload)
        pl_btns.addWidget(self.btn_open_plugins)
        pl_btns.addStretch(1)
        vpl.addLayout(pl_btns)
        tabs.addTab(w_pl, "Plugins")

        # Tools tab
        w_tools = QDialog()
        vt = QVBoxLayout(w_tools)
        tool_row = QHBoxLayout()
        self.btn_open_backups = QPushButton("فتح مجلد النسخ الاحتياطي")
        self.btn_open_app = QPushButton("فتح مجلد البرنامج")
        tool_row.addWidget(self.btn_open_backups)
        tool_row.addWidget(self.btn_open_app)
        tool_row.addStretch(1)
        vt.addLayout(tool_row)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        vt.addWidget(self.log, 1)
        tabs.addTab(w_tools, "Tools")

        # Close
        btm = QHBoxLayout()
        btn_close = QPushButton("إغلاق")
        btn_close.clicked.connect(self.close)
        btm.addStretch(1)
        btm.addWidget(btn_close)
        lay.addLayout(btm)

        self.btn_reload.clicked.connect(self._reload_plugins)
        self.btn_open_plugins.clicked.connect(self._open_plugins_folder)
        self.btn_open_backups.clicked.connect(self._open_backups_folder)
        self.btn_open_app.clicked.connect(self._open_app_folder)

        self._refresh()

    def _plugins_dir(self) -> Path:
        try:
            return self.mw._plugins_dir()
        except Exception:
            return Path(__file__).resolve().parent / "plugins"

    def _refresh(self):
        self.lst.clear()
        loaded = getattr(self.mw, "_loaded_plugins", []) or []
        if not loaded:
            self.lst.addItem("(لا يوجد Plugins محمّلة)")
        else:
            for n in loaded:
                self.lst.addItem(n)

        try:
            pdir = self._plugins_dir()
            self.log.setPlainText(
                f"Plugins folder: {pdir}\n"
                f"Loaded: {', '.join(loaded) if loaded else '-'}\n"
                f"Tip: ضع ملف plugin مثل my_plugin.py وفيه دالة register(main_window)"
            )
        except Exception:
            pass

    def _reload_plugins(self):
        try:
            self.mw._load_plugins_safe()
        except Exception:
            pass
        self._refresh()

    def _open_plugins_folder(self):
        pdir = self._plugins_dir()
        try:
            pdir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        _open_folder(pdir)

    def _open_backups_folder(self):
        try:
            bd = self.mw.tab_settings._get_backup_dir()  # type: ignore
        except Exception:
            try:
                bd = self.mw.tab_settings._get_db_base_dir()  # type: ignore
            except Exception:
                bd = Path.cwd()
        _open_folder(Path(bd))

    def _open_app_folder(self):
        try:
            _open_folder(Path(__file__).resolve().parent)
        except Exception:
            pass
