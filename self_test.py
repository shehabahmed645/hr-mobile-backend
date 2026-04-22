# -*- coding: utf-8 -*-

import os
import sys
import traceback


def main():
    # Make Qt run headless (no UI) for smoke test
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    # Ensure local imports
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)

    # 1) Import core modules
    import models  # noqa: F401
    import db  # noqa: F401
    import services  # noqa: F401

    # 2) Initialize DB (creates tables if needed)
    from db import get_engine, init_db

    engine = get_engine("hr.db")
    init_db(engine)

    # 3) Import UI and build main window without starting event loop
    from sqlalchemy.orm import sessionmaker
    from PySide6.QtWidgets import QApplication
    from ui_main import MainWindow

    Session = sessionmaker(bind=engine, autoflush=False, future=True)
    _app = QApplication.instance() or QApplication([])
    _w = MainWindow(Session)

    print("SELF_TEST_OK")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("SELF_TEST_FAIL")
        traceback.print_exc()
        raise
