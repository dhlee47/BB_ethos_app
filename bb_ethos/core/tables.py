"""Assemble per-recording results into the output tables (SPEC sections 5-6).

`items` everywhere is a list of (group, Recording, RecordingResult) already in
output order (grouped, so each group is a contiguous block of columns).
Shorter recordings are padded with blanks (NaN), never zeros.
"""

import numpy as np
import pandas as pd

from .. import __version__


def behavior_label(behavior: str) -> str:
    return behavior.replace("_", " ").capitalize()


def bin_label(index: int, bin_minutes: float) -> str:
    start, end = round(index * bin_minutes, 6), round((index + 1) * bin_minutes, 6)
    return f"{start:g}-{end:g} min"


def _stack(arrays: list, dtype=float) -> np.ndarray:
    n = max((len(a) for a in arrays), default=0)
    data = np.full((n, len(arrays)), np.nan, dtype=float)
    for j, a in enumerate(arrays):
        data[: len(a), j] = a
    return data


def cumulative_table(items: list, behavior: str, measure: str, step_seconds: float) -> pd.DataFrame:
    """measure: 'seconds' or 'bouts'. Index = time in seconds."""
    arrays = [getattr(res.behaviors[behavior], f"cumulative_{measure}") for _, _, res in items]
    data = _stack(arrays)
    index = pd.Index(np.round(np.arange(len(data)) * step_seconds, 6), name="Time (s)")
    return _finish(data, index, [g for g, _, _ in items], measure)


def binned_table(items: list, behavior: str, measure: str, bin_minutes: float) -> pd.DataFrame:
    arrays = [getattr(res.behaviors[behavior], f"binned_{measure}") for _, _, res in items]
    data = _stack(arrays)
    index = pd.Index([bin_label(i, bin_minutes) for i in range(len(data))], name="Time bin")
    return _finish(data, index, [g for g, _, _ in items], measure)


def has_distance(items: list) -> bool:
    return any(res.distance is not None for _, _, res in items)


def distance_sheet_name(settings) -> str:
    return f"Distance ({settings.distance_label})"


def distance_cumulative_table(items: list, step_seconds: float) -> pd.DataFrame:
    arrays = [res.distance.cumulative if res.distance is not None else np.array([]) for _, _, res in items]
    data = _stack(arrays)
    index = pd.Index(np.round(np.arange(len(data)) * step_seconds, 6), name="Time (s)")
    return _finish(data, index, [g for g, _, _ in items], "distance")


def distance_binned_table(items: list, bin_minutes: float) -> pd.DataFrame:
    arrays = [res.distance.binned if res.distance is not None else np.array([]) for _, _, res in items]
    data = _stack(arrays)
    index = pd.Index([bin_label(i, bin_minutes) for i in range(len(data))], name="Time bin")
    return _finish(data, index, [g for g, _, _ in items], "distance")


def _finish(data, index, groups, measure) -> pd.DataFrame:
    df = pd.DataFrame(data, index=index, columns=groups)
    if measure == "bouts":
        return df.astype("Int64")
    return df.round(6)


def summary_table(items: list, behaviors: list, settings=None) -> pd.DataFrame:
    unit = settings.distance_label if settings is not None else "cm"
    with_distance = settings is not None and settings.distance_enabled and has_distance(items)
    rows = []
    for group, rec, res in items:
        row = {
            "Group": group,
            "Animal": rec.animal_id,
            "Capture date": rec.capture_date or "",
            "Capture time": rec.capture_time or "",
            "Recording length (min)": round(res.duration_minutes, 3),
        }
        for b in behaviors:
            r, label = res.behaviors[b], behavior_label(b)
            row[f"{label} total (seconds)"] = round(r.total_seconds, 6)
            row[f"{label} bouts"] = r.total_bouts
            row[f"{label} mean bout (seconds)"] = round(r.mean_bout_seconds, 6)
            row[f"{label} median bout (seconds)"] = round(r.median_bout_seconds, 6)
            row[f"{label} % of recording time"] = round(r.percent_time, 4)
        if with_distance:
            d = res.distance
            row[f"Distance total ({unit})"] = round(d.total, 6) if d is not None else np.nan
            row[f"Distance mean speed ({unit}/s)"] = round(d.mean_speed, 6) if d is not None else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def _distance_info(items: list, settings) -> str:
    if not settings.distance_enabled:
        return "off"
    n = sum(1 for _, _, res in items if res.distance is not None)
    if n == 0:
        return "on, but no features.h5 was usable"
    calib = "" if settings.distance_unit == "px" else f", {settings.pixels_per_mm:g} pixels per mm"
    missing = [rec.folder_name for _, rec, res in items if res.distance is None]
    text = f"on, unit {settings.distance_unit}{calib}, {n} of {len(items)} animals"
    if missing:
        text += "; no distance for: " + ", ".join(missing)
    return text


def run_info(items: list, settings, grouping, input_folder, warnings: list):
    """Return (key/value DataFrame, recordings DataFrame) for the Run info sheet."""
    from datetime import datetime

    thresholds = ", ".join(f"{b}: {settings.threshold_for(b):g}" for b in settings.behaviors)
    last_bin = items[0][2].last_bin_seconds if items else float("nan")
    overrides = grouping.manual_overrides_text()
    pairs = [
        ("Software", f"BB ethos v{__version__}"),
        ("Run date/time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("Input folder", str(input_folder)),
        ("Frame rate (fps)", f"{settings.fps:g}"),
        ("Thresholds (probability >)", thresholds),
        ("Cumulative step (seconds)", f"{settings.step_seconds:g}"),
        ("Bin width (minutes)", f"{settings.bin_minutes:g}"),
        ("Behaviors", ", ".join(settings.behaviors)),
        ("Grouped by variables", ", ".join(grouping.selected_vars) or "(none: all groups set manually)"),
        ("Manual group overrides", "; ".join(overrides) if overrides else "(none)"),
        ("Distance traveled", _distance_info(items, settings)),
        ("Warnings", " | ".join(warnings) if warnings else "(none)"),
        ("", ""),
        ("Definitions", ""),
        ("Seconds", "Frames above threshold divided by the frame rate."),
        ("Bout", "A run of consecutive frames above threshold. Counted at the time of its first frame."),
        ("Cumulative sheets", "Value at time t covers the first t seconds of the recording; sampled after "
                              "cumulating at full frame resolution. Blank after a recording ends."),
        ("Binned sheets", "Seconds / bouts that start within each time bin. A final partial bin counts only "
                          "the data that exists. Blank after a recording ends."),
        ("Columns", "One column per animal, ordered by group. The first row is the group name."),
        ("Distance", "Sum of frame-to-frame steps of the centroid (features.h5 centroid_x / centroid_y). "
                     "Every frame is used, including those without animal detection. Cumulative value at "
                     "time t = distance in the first t seconds; binned = steps that end inside the bin."),
    ]
    kv = pd.DataFrame(pairs, columns=["Setting", "Value"])
    recs = pd.DataFrame([
        {
            "Column order": i + 1,
            "Group": group,
            "Animal": rec.animal_id,
            "Capture date": rec.capture_date or "",
            "Capture time": rec.capture_time or "",
            "Frames": res.n_frames,
            "Length (min)": round(res.duration_minutes, 3),
            "Source file": str(rec.csv_path),
            "features.h5": str(rec.features_path) if rec.features_path else "",
        }
        for i, (group, rec, res) in enumerate(items)
    ])
    return kv, recs
