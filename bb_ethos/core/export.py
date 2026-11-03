"""Write the three workbooks (Cumulative, Binned, Summary) and optional CSVs."""

import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font

from . import tables

_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def sheet_name(behavior: str, measure: str) -> str:
    return _BAD_SHEET_CHARS.sub("", f"{tables.behavior_label(behavior)} ({measure})")[:31]


def _write_run_info(writer, kv: pd.DataFrame, recs: pd.DataFrame):
    kv.to_excel(writer, sheet_name="Run info", index=False)
    recs.to_excel(writer, sheet_name="Run info", index=False, startrow=len(kv) + 3)
    ws = writer.sheets["Run info"]
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 60
    for cell in ws[1]:
        cell.font = Font(bold=True)


def _style_data_sheet(ws):
    ws.freeze_panes = "B2"
    ws.column_dimensions["A"].width = 14
    for cell in ws[1]:
        cell.font = Font(bold=True)


def _write_workbook(path: Path, sheets: dict, kv, recs, index_label: str, csv_dir: Path | None):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=df.index.name is not None)
            _style_data_sheet(writer.sheets[name])
        _write_run_info(writer, kv, recs)
    if csv_dir is not None:
        csv_dir.mkdir(parents=True, exist_ok=True)
        for name, df in sheets.items():
            safe = re.sub(r"[^\w.() -]", "_", f"{path.stem}__{name}")
            df.to_csv(csv_dir / f"{safe}.csv", index=df.index.name is not None)


def write_outputs(items: list, settings, grouping, input_folder: Path, out_dir: Path,
                  warnings: list, prefix: str | None = None) -> list:
    """Write Cumulative.xlsx, Binned.xlsx, Summary.xlsx. Returns the paths written."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    prefix = prefix or Path(input_folder).name or "results"
    behaviors = list(settings.behaviors)
    kv, recs = tables.run_info(items, settings, grouping, input_folder, warnings)
    csv_dir = (out_dir / f"{prefix}_{stamp}_csv") if settings.export_csv else None

    cumulative, binned = {}, {}
    for b in behaviors:
        for measure in ("seconds", "bouts"):
            name = sheet_name(b, measure)
            cumulative[name] = tables.cumulative_table(items, b, measure, settings.step_seconds)
            binned[name] = tables.binned_table(items, b, measure, settings.bin_minutes)
    if settings.distance_enabled and tables.has_distance(items):
        name = tables.distance_sheet_name(settings)
        cumulative[name] = tables.distance_cumulative_table(items, settings.step_seconds)
        binned[name] = tables.distance_binned_table(items, settings.bin_minutes)
    summary = {"Summary": tables.summary_table(items, behaviors, settings)}

    written = []
    for label, sheets in (("Cumulative", cumulative), ("Binned", binned), ("Summary", summary)):
        path = out_dir / f"{prefix}_{label}_{stamp}.xlsx"
        _write_workbook(path, sheets, kv, recs, label, csv_dir)
        written.append(path)
    return written
