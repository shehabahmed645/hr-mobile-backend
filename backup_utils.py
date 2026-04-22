
# -*- coding: utf-8 -*-
"""
Backup/Restore utilities for HR System.
- Creates a ZIP backup containing the main SQLite DB (hr.db) and app settings json if exists.
- Stores backups under <db_dir>/backups
This module is designed to be safe: it never deletes the current DB; on restore it keeps a safety copy first.
"""
from __future__ import annotations
import os
import zipfile
import shutil
from datetime import datetime
from pathlib import Path

def _safe_mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p

def get_db_path() -> Path:
    # Import locally to avoid circular imports at startup
    try:
        from db import resolve_db_path  # type: ignore
        return Path(resolve_db_path()).resolve()
    except Exception:
        # Fallback: local hr.db in cwd
        return Path(os.getcwd()).joinpath("hr.db").resolve()

def get_backup_dir() -> Path:
    db_path = get_db_path()
    return _safe_mkdir(db_path.parent / "backups")

def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def create_backup(tag: str = "AUTO") -> Path:
    db_path = get_db_path()
    backup_dir = get_backup_dir()
    backup_name = f"HR_Backup_{tag}_{_timestamp()}.zip"
    out = backup_dir / backup_name

    # Optional: include a local config file if present
    candidates = []
    if db_path.exists():
        candidates.append(db_path)
    # common settings files (if any)
    for fn in ["app_settings.json", "config.json"]:
        p = db_path.parent / fn
        if p.exists():
            candidates.append(p)

    # Write zip
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in candidates:
            z.write(p, arcname=p.name)

    return out

def list_backups() -> list[Path]:
    bdir = get_backup_dir()
    zips = sorted(bdir.glob("HR_Backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    return zips

def restore_backup(backup_zip: Path) -> Path:
    backup_zip = Path(backup_zip).resolve()
    if not backup_zip.exists():
        raise FileNotFoundError(str(backup_zip))

    db_path = get_db_path()
    bdir = get_backup_dir()

    # Safety copy current db
    if db_path.exists():
        safety = bdir / f"SAFETY_BEFORE_RESTORE_{_timestamp()}.db"
        shutil.copy2(db_path, safety)

    # Extract db from zip
    with zipfile.ZipFile(backup_zip, "r") as z:
        names = z.namelist()
        if "hr.db" not in names:
            raise RuntimeError("Backup does not contain hr.db")
        tmp_dir = bdir / f"_tmp_restore_{_timestamp()}"
        _safe_mkdir(tmp_dir)
        z.extract("hr.db", path=tmp_dir)
        extracted = tmp_dir / "hr.db"
        shutil.copy2(extracted, db_path)
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return db_path

def last_backup_path() -> Path | None:
    items = list_backups()
    return items[0] if items else None
