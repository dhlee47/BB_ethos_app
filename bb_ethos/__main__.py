"""`python -m bb_ethos`. With no console window (pythonw), a crash at startup would be
silent, so any startup failure is logged and shown in a message box."""

import sys
import traceback


def _report_startup_failure(details: str):
    log = None
    try:
        import os
        from pathlib import Path

        folder = Path(os.environ.get("APPDATA", str(Path.home()))) / "BB_ethos"
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "startup_error.log"
        log.write_text(details, encoding="utf-8")
    except Exception:
        pass
    try:
        import ctypes

        last_line = details.strip().splitlines()[-1] if details.strip() else ""
        ctypes.windll.user32.MessageBoxW(
            0,
            f"BB ethos couldn't start.\n\n{last_line}\n\nDetails were saved to:\n{log}",
            "BB ethos", 0x10)
    except Exception:
        pass


try:
    from .app import main

    code = main()
except SystemExit:
    raise
except BaseException:
    _report_startup_failure(traceback.format_exc())
    code = 1
sys.exit(code)
