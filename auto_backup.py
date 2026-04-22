import os
import zipfile
import shutil
from pathlib import Path
from datetime import datetime


def resolve_db_path(db_filename: str = "hr.db") -> Path:
    override = os.environ.get("HR_APP_DB")
    if override:
        return Path(override)

    local = Path(db_filename)

    try:
        profile = os.environ.get("HR_APP_PROFILE", "HRApp")
        base = Path(os.environ.get("LOCALAPPDATA", os.environ.get("APPDATA", ".")))
        appdir = base / profile
        appdir.mkdir(parents=True, exist_ok=True)
        stable = appdir / db_filename
    except Exception:
        stable = local

    if stable.exists():
        return stable
    if local.exists():
        # try migrate
        try:
            if stable != local:
                stable.write_bytes(local.read_bytes())
                return stable
        except Exception:
            pass
        return local

    # fallback
    return stable


def should_skip(p: Path) -> bool:
    parts = [x.lower() for x in p.parts]
    return ("backups_full" in parts) or ("backups" in parts)


def main() -> int:
    db_path = resolve_db_path("hr.db").resolve()
    base = db_path.parent
    backup_dir = base / "backups_full"
    backup_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_zip = backup_dir / f"HR_FULL_BACKUP_{ts}.zip"

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(base):
            root_p = Path(root)
            if should_skip(root_p):
                continue
            dirs[:] = [d for d in dirs if not should_skip(root_p / d)]
            for fn in files:
                fp = root_p / fn
                if should_skip(fp):
                    continue
                if fp.name.lower().endswith(".lock"):
                    continue
                rel = fp.relative_to(base)
                try:
                    zf.write(fp, arcname=str(rel))
                except Exception:
                    pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
