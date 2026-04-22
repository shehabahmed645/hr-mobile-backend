from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterable


def _unique_existing_paths(paths: Iterable[Path]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        try:
            p = str(raw.resolve())
        except Exception:
            p = str(raw)
        if not p or p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        out.append(p)
    return out


def configure_runtime_paths(anchor_file: str | None = None) -> str:
    """Stabilize import/resource paths for normal Python runs and packaged builds.

    Returns the resolved application base directory.
    """
    if getattr(sys, "_MEIPASS", None):
        base_dir = Path(getattr(sys, "_MEIPASS")).resolve()
    elif anchor_file:
        base_dir = Path(anchor_file).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent

    candidate_paths = [
        base_dir,
        base_dir / "plugins",
        base_dir / "plugins" / "advanced_attendance",
        base_dir / "plugins" / "attendance_daily",
        base_dir / "tools",
        base_dir / "setup_tools",
    ]

    for p in reversed(_unique_existing_paths(candidate_paths)):
        if p not in sys.path:
            sys.path.insert(0, p)

    os.environ.setdefault("HR_SYSTEM_PRO_BASE_DIR", str(base_dir))
    return str(base_dir)
