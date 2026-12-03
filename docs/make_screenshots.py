"""Regenerate the screenshots used in README.md from synthetic example data.

    .venv\\Scripts\\python docs\\make_screenshots.py

Nothing here touches real data: it writes a small made-up experiment to a temp folder, drives the
real window through it, and saves PNGs to docs/img/.
"""

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows:darkmode=0")   # screenshots in light mode
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem  # noqa: E402

from bb_ethos.gui.main_window import MainWindow  # noqa: E402
from bb_ethos.gui.settings_dialog import SettingsDialog  # noqa: E402
from helpers import write_recording, write_summary  # noqa: E402

OUT = ROOT / "docs" / "img"
FRAMES = 45 * 60 * 30          # 30 minutes at 45 fps
rng = np.random.default_rng(7)


def make_dataset(base: Path) -> Path:
    data = base / "Example_experiment"
    data.mkdir()
    # Group names are deliberately neutral: the app does not care what a compound is called,
    # and the documentation should not state what is being dosed.
    rows, treatments = [], [("A", "0"), ("B", "0.1"), ("B", "1")]
    n = 0
    for tname, dose in treatments:
        for _ in range(4):
            n += 1
            rate = {"A": 3, "B": 6 if dose == "0.1" else 11}[tname]
            runs = {"scratch": [], "groom": [], "lick": []}
            for beh, k in (("scratch", rate), ("groom", 5), ("lick", 3)):
                starts = np.sort(rng.integers(0, FRAMES - 600, k))
                last = -1
                for s in starts:
                    if s > last:
                        length = int(rng.integers(20, 160))
                        runs[beh].append((int(s), length))
                        last = int(s) + length
            when = dt.datetime(2026, 10, 7, 14, 0) + dt.timedelta(minutes=5 * n)
            name = f"{when:%Y-%m-%d_%H-%M-%S}_{n}"
            write_recording(data, name, FRAMES, runs)
            if n != 12:     # leave the last animal out of the summary file on purpose
                rows.append((str(n), "2026-10-07", f"{when:%I:%M:%S %p}".lstrip("0"),
                             {"Compound": tname, "Dose": dose}))
    write_summary(data, "ethos_summary_example.csv", rows, ["Compound", "Dose"])
    return data


SHOWN_ROOT = None      # real temp folder -> neutral path in the pictures


def scrub(widget):
    from PySide6.QtWidgets import QLabel, QLineEdit
    for w in widget.findChildren(QLabel) + widget.findChildren(QLineEdit):
        text = w.text()
        if SHOWN_ROOT and str(SHOWN_ROOT[0]) in text:
            w.setText(text.replace(str(SHOWN_ROOT[0]), SHOWN_ROOT[1]))


def shot(widget, name):
    QApplication.processEvents()
    scrub(widget)
    widget.grab().save(str(OUT / name))
    print("saved", name)


def excel_preview(xlsx: Path, sheet: str, name: str, rows: int = 7, cols: int = 7):
    df = pd.read_excel(xlsx, sheet_name=sheet, header=None).iloc[:rows, :cols].fillna("")
    t = QTableWidget(len(df), len(df.columns))
    t.horizontalHeader().setVisible(False)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    for r in range(len(df)):
        for c in range(len(df.columns)):
            v = df.iat[r, c]
            item = QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v))
            if r == 0:
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            t.setItem(r, c, item)
    t.resizeColumnsToContents()
    t.resize(sum(t.columnWidth(c) for c in range(t.columnCount())) + 4, t.rowHeight(0) * len(df) + 4)
    t.show()
    shot(t, name)
    t.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    tmp = Path(tempfile.mkdtemp(prefix="bb_ethos_shots_"))
    data = make_dataset(tmp)
    global SHOWN_ROOT
    SHOWN_ROOT = (tmp, "C:\Lab\Data")

    win = MainWindow(blocking=True, load_saved=False)
    win.output_folder = str(tmp / "results")
    win.info = win.warn = win.error = lambda t, m: None
    win.show()
    shot(win, "01_start.png")

    win.load_folder(str(data))
    win.table.clearSelection()
    shot(win, "02_loaded.png")          # animal 12 has no summary row, so it needs a group

    last = win.model.rowCount() - 1
    win.model.setData(win.model.index(last, win.model.group_column), "Compound B + Dose 1")
    shot(win, "03_manual_group.png")
    win.table.clearSelection()

    dlg = SettingsDialog(win.settings, win.available_behaviors, win.output_folder, win.folder, win,
                         distance_available=False)
    dlg.show()
    shot(dlg, "04_settings.png")
    dlg.close()

    win.run()
    shot(win, "05_done.png")

    results = sorted((tmp / "results").glob("*_Binned_*.xlsx"))
    if results:
        sheets = pd.ExcelFile(results[0]).sheet_names
        pick = next((s for s in sheets if s.lower().startswith("scratch") and "second" in s.lower()), sheets[0])
        excel_preview(results[0], pick, "06_binned_sheet.png")
    summaries = sorted((tmp / "results").glob("*_Summary_*.xlsx"))
    if summaries:
        excel_preview(summaries[0], pd.ExcelFile(summaries[0]).sheet_names[0], "07_summary_sheet.png", rows=6, cols=8)
    win.close()


if __name__ == "__main__":
    main()
