"""Program entry point: window by default, `cli` for headless, `--smoke-test` for builds."""

import os
import sys
import tempfile
from pathlib import Path

# The palette (deep green, teal and plum on pale mint) deliberately echoes the internal web
# tool these users already live in, so the app reads as part of the same toolset rather than a
# stray script. Every shade is kept soft and high-contrast so dense tables stay legible.
GREEN, GREEN_DARK, TEAL = "#2B5F51", "#224C41", "#57B6B3"
TEAL_TINT, MINT, HEADER_BG = "#E4F3F2", "#F1F8F8", "#E3EFEF"
PLUM, PLUM_DARK, PLUM_TINT = "#993366", "#6E2349", "#F6E6EE"
TEXT, MUTED, BORDER, BORDER_STRONG = "#1F2D2A", "#5B6B67", "#CFE0DE", "#9CC7C4"

STYLE = f"""
QWidget {{ font-size: 13px; }}
QFrame#banner {{ background: {GREEN}; }}
QLabel#bannerTitle {{ color: #FFFFFF; font-size: 17px; font-weight: 600; }}
QLabel#bannerSub {{ color: #BFE3E1; font-size: 12px; }}
QLabel#sectionLabel {{ font-weight: 600; color: {GREEN}; min-width: 64px; padding-top: 5px; }}
QLabel#hint {{ color: {MUTED}; }}
QLabel#emptyMessage {{ font-size: 16px; color: {GREEN}; padding: 12px; }}

QPushButton {{ border: 1px solid {BORDER_STRONG}; border-radius: 5px; padding: 5px 14px;
              background: #FFFFFF; color: {TEXT}; }}
QPushButton:hover {{ background: {TEAL_TINT}; }}
QPushButton#chip {{ border: 1px solid {BORDER_STRONG}; border-radius: 13px; padding: 4px 12px;
                    background: #FFFFFF; color: {GREEN}; }}
QPushButton#chip:hover {{ background: {TEAL_TINT}; }}
QPushButton#chip:checked {{ background: {GREEN}; border-color: {GREEN}; color: #FFFFFF; }}
QPushButton#groupChip {{ border: 1px solid {TEAL}; border-radius: 11px; padding: 3px 10px;
                         background: {TEAL_TINT}; color: #1F4A3E; }}
QPushButton#groupChipManual {{ border: 1px solid {PLUM}; border-radius: 11px; padding: 3px 10px;
                               background: {PLUM_TINT}; color: {PLUM_DARK}; }}
QPushButton#groupChipMissing {{ border: 1px solid #D9534F; border-radius: 11px; padding: 3px 10px;
                                background: #FCE8E6; color: #8E2A27; }}
QPushButton#runButton {{ background: {GREEN}; color: #FFFFFF; border: none; border-radius: 6px;
                         padding: 7px 26px; font-weight: 600; }}
QPushButton#runButton:hover {{ background: {GREEN_DARK}; }}
QPushButton#linkButton, QToolButton#linkButton {{ color: {PLUM}; background: transparent; border: none;
                                                  padding: 4px 6px; font-weight: 600; }}
QPushButton#linkButton:hover, QToolButton#linkButton:hover {{ color: {PLUM_DARK}; }}

QFrame#settingsStrip {{ background: {HEADER_BG}; border-radius: 6px; }}
QTableView {{ background: #FFFFFF; alternate-background-color: #F6FAFA; gridline-color: #DCE8E6;
              border: 1px solid {BORDER}; }}
QHeaderView::section {{ background: {HEADER_BG}; color: {GREEN}; font-weight: 600; padding: 5px 6px;
                        border: none; border-right: 1px solid {BORDER}; border-bottom: 1px solid {BORDER}; }}
QLineEdit {{ background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 4px; padding: 3px 6px; }}
QLineEdit:focus {{ border-color: {TEAL}; }}
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 4px; background: #FFFFFF; text-align: center; }}
QProgressBar::chunk {{ background: {TEAL}; border-radius: 3px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 6px; margin-top: 12px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {GREEN}; font-weight: 600; }}
QMenuBar {{ background: {MINT}; }}
QMenuBar::item:selected {{ background: {TEAL_TINT}; }}
QMenu {{ background: #FFFFFF; border: 1px solid {BORDER}; }}
QMenu::item:selected {{ background: #BFE3E1; color: {TEXT}; }}
"""


def apply_style(app):
    from PySide6.QtGui import QColor, QPalette

    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: MINT, QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: "#FFFFFF", QPalette.ColorRole.AlternateBase: "#F6FAFA",
        QPalette.ColorRole.Text: TEXT, QPalette.ColorRole.Button: "#FFFFFF",
        QPalette.ColorRole.ButtonText: TEXT, QPalette.ColorRole.Highlight: "#A9D8D5",
        QPalette.ColorRole.HighlightedText: TEXT, QPalette.ColorRole.ToolTipBase: "#FFFFFF",
        QPalette.ColorRole.ToolTipText: TEXT, QPalette.ColorRole.PlaceholderText: "#7C8B87",
        QPalette.ColorRole.Link: PLUM,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    app.setPalette(pal)                      # always light, whatever the Windows theme is
    app.setStyleSheet(STYLE)


def smoke_test(args: list) -> int:
    """Build the window, load synthetic data, run an analysis, save a screenshot.

    Used to check a packaged build on a machine with no Python. Writes
    smoke_ok.txt (or smoke_failed.txt) into the given folder.
    """
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    out = Path(args[0]) if args else Path(tempfile.mkdtemp(prefix="bb_ethos_smoke_"))
    out.mkdir(parents=True, exist_ok=True)
    try:
        import numpy as np
        import pandas as pd
        from PySide6.QtWidgets import QApplication

        from . import __version__
        from .core import pipeline
        from .gui.main_window import MainWindow

        data = out / "data"
        cols = ["frame", "prob_not_moving", "prob_locomotion", "prob_rear", "prob_groom",
                "prob_lick", "prob_scratch", "prob_others", "pred_idx"]
        rng = np.random.default_rng(0)
        rows = []
        for i, dose in enumerate(["0", "1", "0", "1"], start=1):
            folder = data / f"2026-01-01_10-00-00_{i}" / "ethos"
            folder.mkdir(parents=True, exist_ok=True)
            n = 45 * 60 * (6 if i % 2 else 10)
            df = pd.DataFrame({c: rng.uniform(0, 0.5, n) for c in cols})
            df["frame"] = np.arange(n)
            df.loc[100:160, "prob_scratch"] = 0.99
            df.loc[2000:2050, "prob_groom"] = 0.99
            df.to_csv(folder / "infer_labels_probs.csv", index=False)
            rows.append({"name": str(i), "PV: Capture Date": "2026-01-01", "PV: Capture Time": "10:00:00 AM",
                         "PV: Dose (mg)": dose})
        pd.DataFrame(rows).to_csv(data / "ethos_summary_smoke.csv", index=False)

        app = QApplication.instance() or QApplication([])
        apply_style(app)
        win = MainWindow(blocking=True, load_saved=False)
        win.show()
        win.load_folder(str(data))
        assert win.state is not None and len(win.state.recordings) == 4, "window did not load the folder"
        assert [g for g, _ in win.state.groups_summary()] == ["Dose 0 mg", "Dose 1 mg"], "unexpected groups"
        paths, _ = pipeline.run_and_export(win.state, win.settings, data, out / "results")
        assert len(paths) == 3 and all(p.exists() for p in paths), "workbooks were not written"
        win.resize(1040, 560)
        for _ in range(3):
            app.processEvents()
        win.grab().save(str(out / "window.png"))
        (out / "smoke_ok.txt").write_text(f"BB ethos {__version__} smoke test passed\n")
        return 0
    except Exception:
        import traceback
        (out / "smoke_failed.txt").write_text(traceback.format_exc())
        return 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "cli":
        from . import cli
        return cli.main(argv[1:])
    if argv and argv[0] == "--smoke-test":
        return smoke_test(argv[1:])

    from PySide6.QtWidgets import QApplication

    from .gui.main_window import MainWindow

    app = QApplication(sys.argv)
    apply_style(app)
    window = MainWindow()
    window.show()
    if argv and os.path.isdir(argv[0]):
        window.load_folder(argv[0])
    return app.exec()
