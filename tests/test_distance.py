import numpy as np
import pytest

from bb_ethos.core import export, io, metrics, pipeline, tables
from bb_ethos.core.grouping import GroupingState
from bb_ethos.core.settings import Settings
from helpers import write_features, write_recording


def line(n, speed_px_per_frame=2.0):
    x = np.arange(n) * speed_px_per_frame
    return x, np.zeros(n)


def settings(**kw):
    base = dict(fps=10.0, bin_minutes=0.5, step_seconds=1.0, distance_unit="px")
    base.update(kw)
    return Settings(**base)


def test_straight_line_total_and_consistency():
    s = settings()
    x, y = line(100)                       # 10 s, 99 steps of 2 px
    d = metrics.compute_distance(x, y, s)
    assert d.total == pytest.approx(198.0)
    assert d.cumulative[0] == 0
    assert d.cumulative[-1] == pytest.approx(d.total)
    assert d.binned.sum() == pytest.approx(d.total)
    assert d.mean_speed == pytest.approx(19.8)


def test_stationary_single_frame_and_partial_bin():
    s = settings()
    d = metrics.compute_distance(np.ones(50), np.ones(50), s)
    assert d.total == 0 and d.cumulative[-1] == 0
    one = metrics.compute_distance(np.array([3.0]), np.array([4.0]), s)
    assert one.total == 0
    x, y = line(400)                       # 40 s, bin = 30 s -> partial last bin
    d = metrics.compute_distance(x, y, s)
    assert len(d.binned) == 2
    assert d.binned.sum() == pytest.approx(d.total) == pytest.approx(d.cumulative[-1])


def test_cm_conversion_and_jump():
    s = settings(distance_unit="cm", pixels_per_mm=10.0)     # 100 px per cm
    d = metrics.compute_distance(np.array([0.0, 300.0, 300.0]), np.array([0.0, 400.0, 400.0]), s)
    assert d.total == pytest.approx(5.0)                     # 500 px


def test_load_centroid_errors(tmp_path):
    import h5py
    p = tmp_path / "features.h5"
    with h5py.File(p, "w") as h:
        h.create_group("g").create_dataset("centroid_x", data=np.zeros(3))
    with pytest.raises(io.DataError, match="centroid"):
        io.load_centroid(p)
    bad = tmp_path / "sub"; bad.mkdir()
    (bad / "features.h5").write_bytes(b"not hdf5")
    with pytest.raises(io.DataError):
        io.load_centroid(bad / "features.h5")


def test_find_features_locations(tmp_path):
    csv = write_recording(tmp_path, "2026-10-26_22-25-23_1", 50, {})
    assert io.find_features(csv) is None
    write_features(tmp_path / "2026-10-26_22-25-23_1", *line(50))
    assert io.find_features(csv).name == "features.h5"
    flat = write_recording(tmp_path, "2026-10-26_22-25-23_2", 50, {}, with_ethos=False)
    write_features(tmp_path / "2026-10-26_22-25-23_2", *line(50))
    assert io.find_features(flat) is not None
    # a features.h5 elsewhere (a sibling _DLC tree) is not looked at
    other = write_recording(tmp_path, "2026-10-26_22-27-31_3", 50, {})
    write_features(tmp_path.parent / (tmp_path.name + "_DLC") / "2026-10-26_22-27-31_3", *line(50))
    assert io.find_features(other) is None


def _batch(tmp_path):
    runs = {"scratch": [(5, 10)]}
    names = ["2026-10-26_22-25-23_1", "2026-10-26_22-25-23_2"]
    for n in names:
        write_recording(tmp_path, n, 450, runs)
    write_features(tmp_path / names[0], *line(450))        # only animal 1 has features
    recs, _ = io.find_recordings(tmp_path)
    state = GroupingState(recs, [])
    state.set_group(recs, "g")
    return state, recs


def test_mixed_batch_and_behavior_unchanged(tmp_path):
    state, recs = _batch(tmp_path)
    s_on = Settings(fps=45, distance_enabled=True, behaviors=["scratch"])
    s_off = Settings(fps=45, distance_enabled=False, behaviors=["scratch"])
    r_on, e1 = pipeline.analyze_all(recs, s_on)
    r_off, e2 = pipeline.analyze_all(recs, s_off)
    assert not e1 and not e2
    for k in r_on:
        a, b = r_on[k].behaviors["scratch"], r_off[k].behaviors["scratch"]
        assert a.total_seconds == b.total_seconds and a.total_bouts == b.total_bouts
    with_d = [r for r in r_on.values() if r.distance is not None]
    assert len(with_d) == 1
    assert [r.distance_note for r in r_on.values() if r.distance is None] == [
        "no features.h5 beside the ethos folder"]
    assert all(r.distance is None for r in r_off.values())


def test_tables_blank_for_missing_and_export(tmp_path):
    state, recs = _batch(tmp_path)
    s = Settings(fps=45, distance_enabled=True, behaviors=["scratch"], distance_unit="cm", pixels_per_mm=9.3)
    res, _ = pipeline.analyze_all(recs, s)
    items = [("g", r, res[r.key]) for r in recs]
    cum = tables.distance_cumulative_table(items, s.step_seconds)
    assert cum.shape[1] == 2 and cum.iloc[:, 1].isna().all() and cum.iloc[-1, 0] > 0
    summ = tables.summary_table(items, ["scratch"], s)
    assert "Distance total (cm)" in summ.columns and summ["Distance total (cm)"].isna().sum() == 1
    d0 = res[recs[0].key].distance
    assert summ["Distance total (cm)"].iloc[0] == pytest.approx(d0.total, abs=1e-5)
    assert d0.total == pytest.approx(2.0 * 449 / 93.0, rel=1e-6)

    paths = export.write_outputs(items, s, state, tmp_path, tmp_path / "out", ["w"])
    import openpyxl
    names = {p.stem.split("_")[-2]: openpyxl.load_workbook(p).sheetnames for p in paths}
    assert "Distance (cm)" in names["Cumulative"] and "Distance (cm)" in names["Binned"]


def test_old_settings_load():
    s = Settings.from_dict({"fps": 30})
    assert s.distance_enabled and s.pixels_per_mm == 9.3 and s.distance_unit == "cm"
    assert any("Pixels per mm" in p for p in Settings(pixels_per_mm=0).validate())
