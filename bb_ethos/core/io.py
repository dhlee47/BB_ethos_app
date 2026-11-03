"""Finding recordings, reading ethos output, and joining the ethos summary.

A "recording" is one infer_labels_probs.csv. Its identity is
(capture date, capture time, animal id) parsed from the folder name
"<date>_<time>_<id...>"; the animal id alone is NOT unique across captures.
"""

import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

PROB_FILE = "infer_labels_probs.csv"
FEATURES_FILE = "features.h5"
PROB_PREFIX = "prob_"
MAX_DEPTH = 4

FOLDER_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_(.+)$")
ID_RE = re.compile(r"^(\d+(?:[-.]\d+)?)")


class DataError(Exception):
    """A problem with a data file, worded for the person running the app."""


# ---------------------------------------------------------------- identity

def normalize_id(text: str) -> str:
    """Leading numeric id, '.'->'-'. '3.1_ID_iso' and '3-1-id-iso' -> '3-1'."""
    text = str(text).strip()
    m = ID_RE.match(text)
    return m.group(1).replace(".", "-") if m else text


def parse_folder_name(name: str):
    """Return (date 'YYYY-MM-DD' | None, time 'HH:MM:SS' | None, animal id)."""
    m = FOLDER_RE.match(name)
    if not m:
        return None, None, normalize_id(name)
    date, tm, rest = m.groups()
    return date, tm.replace("-", ":"), normalize_id(rest)


def natural_key(text: str):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", str(text))]


@dataclass
class Recording:
    csv_path: Path
    folder_name: str
    capture_date: str | None
    capture_time: str | None
    animal_id: str
    variables: dict = field(default_factory=dict)   # from the summary file
    has_summary: bool = False
    n_frames: int | None = None
    features_path: Path | None = None    # features.h5 beside the ethos folder, if any
    status: str = "Ready"

    @property
    def key(self) -> tuple:
        return (self.capture_date or "", self.capture_time or "", self.animal_id)

    @property
    def sort_key(self):
        return (self.capture_date or "", self.capture_time or "", natural_key(self.animal_id))

    @property
    def capture_text(self) -> str:
        if self.capture_date and self.capture_time:
            return f"{self.capture_date} {self.capture_time}"
        return self.capture_date or self.capture_time or ""


# --------------------------------------------------------------- discovery

def _find_prob_csv(folder: Path):
    """CSV directly in folder, or in folder/ethos (case-insensitive)."""
    try:
        entries = {e.name.lower(): e for e in os.scandir(folder)}
    except OSError:
        return None
    if PROB_FILE in entries and entries[PROB_FILE].is_file():
        return Path(entries[PROB_FILE].path)
    ethos = entries.get("ethos")
    if ethos is not None and ethos.is_dir():
        try:
            for e in os.scandir(ethos.path):
                if e.name.lower() == PROB_FILE and e.is_file():
                    return Path(e.path)
        except OSError:
            return None
    return None


def find_features(csv_path: Path):
    """features.h5 in the animal folder: beside the `ethos` folder (or next to the CSV when
    the CSV sits directly in the animal folder). Case-insensitive. None if absent."""
    csv_path = Path(csv_path)
    folder = csv_path.parent
    if folder.name.lower() == "ethos":
        folder = folder.parent
    try:
        for e in os.scandir(folder):
            if e.name.lower() == FEATURES_FILE and e.is_file():
                return Path(e.path)
    except OSError:
        pass
    return None


def find_recordings(root: Path, max_depth: int = MAX_DEPTH):
    """Search root for infer_labels_probs.csv files. Returns (recordings, warnings)."""
    root = Path(root)
    found = []

    def walk(folder: Path, depth: int):
        csv = _find_prob_csv(folder)
        if csv is not None:
            found.append((folder, csv))
            return
        if depth >= max_depth:
            return
        try:
            subs = sorted((e for e in os.scandir(folder) if e.is_dir()), key=lambda e: e.name)
        except OSError:
            return
        for e in subs:
            if not e.name.startswith("."):
                walk(Path(e.path), depth + 1)

    walk(root, 0)

    recordings, warnings, seen = [], [], {}
    for folder, csv in found:
        date, tm, animal_id = parse_folder_name(folder.name)
        rec = Recording(csv_path=csv, folder_name=folder.name, capture_date=date,
                        capture_time=tm, animal_id=animal_id, features_path=find_features(csv))
        if rec.key in seen:
            seen[rec.key] += 1
            warnings.append(f"Two recordings share the same date, time and id ({folder.name}); "
                            f"the second was renamed {animal_id} ({seen[rec.key]}).")
            rec.animal_id = f"{animal_id} ({seen[rec.key]})"
        else:
            seen[rec.key] = 1
        recordings.append(rec)
    recordings.sort(key=lambda r: r.sort_key)
    return recordings, warnings


# ------------------------------------------------------------ summary file

@dataclass
class SummaryTable:
    variables: list                                # variable names, no "PV: " prefix
    rows: dict                                     # key -> {variable: text}
    by_id: dict                                    # animal id -> [row dicts]
    files: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def format_value(value) -> str:
    text = "" if value is None else str(value).strip()
    if text == "" or text.lower() == "nan":
        return ""
    try:
        return f"{float(text):g}"
    except ValueError:
        return text


def _norm_date(text: str) -> str:
    text = str(text).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return text


def _norm_time(text: str) -> str:
    text = str(text).strip()
    for fmt in ("%I:%M:%S %p", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).strftime("%H:%M:%S")
        except ValueError:
            pass
    return text


def load_summaries(folder: Path):
    """Load every ethos_summary_*.csv directly inside folder (None if there are none)."""
    files = sorted(Path(folder).glob("ethos_summary_*.csv"))
    if not files:
        return None
    variables, rows, by_id, warnings = [], {}, {}, []
    for path in files:
        try:
            df = pd.read_csv(path, dtype=str)
        except Exception as exc:  # unreadable / not a csv
            warnings.append(f"Could not read {path.name}: {exc}")
            continue
        needed = ["name", "PV: Capture Date", "PV: Capture Time"]
        missing = [c for c in needed if c not in df.columns]
        if missing:
            warnings.append(f"{path.name} is missing column(s) {', '.join(missing)}; skipped.")
            continue
        pv_cols = [c for c in df.columns
                   if c.startswith("PV: ") and c not in ("PV: Capture Date", "PV: Capture Time")]
        for c in pv_cols:
            name = c[len("PV: "):]
            if name not in variables:
                variables.append(name)
        for _, r in df.iterrows():
            key = (_norm_date(r["PV: Capture Date"]), _norm_time(r["PV: Capture Time"]),
                   normalize_id(r["name"]))
            row = {c[len("PV: "):]: format_value(r[c]) for c in pv_cols}
            if key in rows:
                warnings.append(f"Summary has two rows for {key[0]} {key[1]} animal {key[2]}; using the first.")
                continue
            rows[key] = row
            by_id.setdefault(key[2], []).append(row)
    return SummaryTable(variables=variables, rows=rows, by_id=by_id, files=files, warnings=warnings)


def attach_summary(recordings: list, table: SummaryTable | None) -> list:
    """Join summary variables onto recordings. Returns warnings."""
    warnings = list(table.warnings) if table else []
    if table is None:
        for rec in recordings:
            rec.status = "no summary file"
        return warnings
    unmatched = 0
    for rec in recordings:
        row = table.rows.get(rec.key)
        if row is None and rec.capture_date is None:
            candidates = table.by_id.get(rec.animal_id, [])
            row = candidates[0] if len(candidates) == 1 else None
        if row is None:
            rec.has_summary, rec.variables = False, {}
            rec.status = "no summary row"
            unmatched += 1
        else:
            rec.has_summary, rec.variables = True, dict(row)
    if unmatched:
        warnings.append(f"{unmatched} recording(s) have no matching row in the summary file; "
                        f"assign their groups by hand.")
    return warnings


# ---------------------------------------------------------------- CSV data

def _retry(fn, attempts: int = 2):
    for i in range(attempts):
        try:
            return fn()
        except OSError:
            if i == attempts - 1:
                raise
            time.sleep(1.0)


def read_behavior_names(csv_path: Path) -> list:
    """Behaviors available in a file = its prob_<name> columns."""
    header = _retry(lambda: pd.read_csv(csv_path, nrows=0))
    return [c[len(PROB_PREFIX):] for c in header.columns if c.startswith(PROB_PREFIX)]


def load_probabilities(csv_path: Path, behaviors: list) -> dict:
    """Return {behavior: float32 array}. Raises DataError with a plain message."""
    csv_path = Path(csv_path)
    try:
        available = read_behavior_names(csv_path)
    except OSError as exc:
        raise DataError(f"Couldn't read {csv_path}: {exc.strerror or exc}.") from exc
    except Exception as exc:
        raise DataError(f"{csv_path.name} doesn't look like an ethos probability file ({exc}).") from exc
    missing = [b for b in behaviors if b not in available]
    if missing:
        raise DataError(f"{csv_path} is missing column(s) "
                        f"{', '.join(PROB_PREFIX + b for b in missing)}.")
    cols = [PROB_PREFIX + b for b in behaviors]
    try:
        df = _retry(lambda: pd.read_csv(csv_path, usecols=cols, dtype=np.float32))
    except OSError as exc:
        raise DataError(f"Couldn't read {csv_path}: {exc.strerror or exc}.") from exc
    return {b: df[PROB_PREFIX + b].to_numpy() for b in behaviors}


def count_frames(csv_path: Path) -> int:
    """Number of data rows, counted quickly without parsing the file."""
    newlines, last = 0, b"\n"
    with open(csv_path, "rb") as fh:
        while chunk := fh.read(1 << 22):
            newlines += chunk.count(b"\n")
            last = chunk[-1:]
    lines = newlines + (0 if last == b"\n" else 1)
    return max(0, lines - 1)


def load_centroid(features_path: Path):
    """Return (x, y, fps_in_file or None) from a features.h5. Raises DataError with a plain message."""
    import h5py

    features_path = Path(features_path)

    def read():
        with h5py.File(features_path, "r") as h:
            group = next((h[k] for k in h if isinstance(h[k], h5py.Group) and "centroid_x" in h[k]), None)
            if group is None and "centroid_x" in h:
                group = h
            if group is None or "centroid_y" not in group:
                raise DataError(f"{features_path} has no centroid_x / centroid_y.")
            x = group["centroid_x"][:].astype(np.float64)
            y = group["centroid_y"][:].astype(np.float64)
            fps = float(group["fps"][()]) if "fps" in group else None
            return x, y, fps

    try:
        x, y, fps = _retry(read)
    except DataError:
        raise
    except OSError as exc:
        raise DataError(f"Couldn't read {features_path}: {getattr(exc, 'strerror', None) or exc}.") from exc
    except Exception as exc:
        raise DataError(f"{features_path.name} doesn't look like a features file ({exc}).") from exc
    if len(x) != len(y):
        raise DataError(f"{features_path} has different numbers of centroid_x and centroid_y values.")
    return x, y, fps
