"""Synthetic ethos data for tests (deterministic, small)."""

import numpy as np
import pandas as pd

COLUMNS = ["frame", "prob_not_moving", "prob_locomotion", "prob_rear", "prob_groom",
           "prob_lick", "prob_scratch", "prob_others", "pred_idx"]


def make_probs(n_frames: int, runs: dict, low: float = 0.1, high: float = 0.99) -> pd.DataFrame:
    """runs: {behavior: [(start_frame, length), ...]} -> DataFrame like infer_labels_probs.csv."""
    df = pd.DataFrame({c: np.full(n_frames, low, dtype=float) for c in COLUMNS})
    df["frame"] = np.arange(n_frames)
    df["pred_idx"] = 0
    for behavior, spans in runs.items():
        for start, length in spans:
            df.loc[start:start + length - 1, f"prob_{behavior}"] = high
    return df


def write_recording(root, folder_name: str, n_frames: int, runs: dict, with_ethos: bool = True):
    folder = root / folder_name
    target = folder / "ethos" if with_ethos else folder
    target.mkdir(parents=True, exist_ok=True)
    path = target / "infer_labels_probs.csv"
    make_probs(n_frames, runs).to_csv(path, index=False)
    return path


def write_summary(root, filename: str, rows: list, variables: list):
    """rows: [(name, 'YYYY-MM-DD', '10:52:43 PM', {variable: value})]."""
    records = []
    for name, date, time, values in rows:
        rec = {"name": name, "PV: Capture Date": date, "PV: Capture Time": time}
        for v in variables:
            rec[f"PV: {v}"] = values.get(v, "")
        rec["scratch:TOTAL_total_time (seconds)"] = 1.0
        records.append(rec)
    pd.DataFrame(records).to_csv(root / filename, index=False)


def write_features(folder, x, y, fps=45, group="b8f146ae-e366-4c20-b55a-ca574017291c"):
    """features.h5 beside the ethos folder (centroid_x / centroid_y under a UUID-named group)."""
    import h5py
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "features.h5"
    with h5py.File(path, "w") as h:
        g = h.create_group(group)
        g.create_dataset("centroid_x", data=np.asarray(x, dtype=np.float32))
        g.create_dataset("centroid_y", data=np.asarray(y, dtype=np.float32))
        g.create_dataset("fps", data=fps)
    return path
