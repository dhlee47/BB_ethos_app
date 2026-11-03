import numpy as np
import pandas as pd
import pytest

from bb_ethos.core import grouping, io, pipeline
from bb_ethos.core.settings import Settings

from helpers import write_recording, write_summary

BIN = 13500


@pytest.fixture
def dataset(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    # three animals; one is shorter and NOT a multiple of 5 minutes
    write_recording(data, "2026-10-07_22-52-43_1", BIN * 2, {"scratch": [(100, 45), (BIN - 100, 300)]})
    write_recording(data, "2026-10-07_22-52-43_2", BIN * 2, {"scratch": [(5000, 90)], "groom": [(0, 450)]})
    write_recording(data, "2026-10-07_22-52-43_3", BIN + 2000, {"scratch": [(BIN + 10, 20)]})
    write_summary(data, "ethos_summary_x.csv", [
        ("1", "2026-10-07", "10:52:43 PM", {"5HT umol/site": "0"}),
        ("2", "2026-10-07", "10:52:43 PM", {"5HT umol/site": "1"}),
        ("3", "2026-10-07", "10:52:43 PM", {"5HT umol/site": "0"}),
    ], ["5HT umol/site"])
    recs, _ = io.find_recordings(data)
    io.attach_summary(recs, io.load_summaries(data))
    state = grouping.GroupingState(recs, ["5HT umol/site"])
    return data, tmp_path / "out", state


def test_end_to_end_outputs(dataset):
    data, out, state = dataset
    paths, warnings = pipeline.run_and_export(state, Settings(), data, out)
    names = sorted(p.name.split("_")[1] for p in paths)
    assert names == ["Binned", "Cumulative", "Summary"]
    assert warnings == []

    cum = next(p for p in paths if "Cumulative" in p.name)
    sheets = pd.read_excel(cum, sheet_name=None, index_col=0)
    assert "Scratch (seconds)" in sheets and "Scratch (bouts)" in sheets and "Run info" in sheets
    assert "Locomotion (seconds)" in sheets

    df = sheets["Scratch (seconds)"]
    # columns ordered by group: both '5HT 0' animals first (1 and 3), then '5HT 1'
    assert list(df.columns)[:2] == ["5HT 0 umol/site", "5HT 0 umol/site.1"]
    assert df.columns[2].startswith("5HT 1 umol/site")
    # animal 3 (shorter) is blank after it ends, not zero
    short = df.iloc[:, 1]
    assert short.notna().sum() < df.iloc[:, 0].notna().sum()
    assert short.dropna().iloc[-1] == pytest.approx(20 / 45)


def test_workbooks_agree_with_each_other(dataset):
    data, out, state = dataset
    paths, _ = pipeline.run_and_export(state, Settings(), data, out)
    by = {p.name.split("_")[1]: p for p in paths}
    cum = pd.read_excel(by["Cumulative"], sheet_name=None, index_col=0)
    binned = pd.read_excel(by["Binned"], sheet_name=None, index_col=0)
    summary = pd.read_excel(by["Summary"], sheet_name="Summary")

    for behavior in ("Scratch", "Groom", "Locomotion"):
        for measure in ("seconds", "bouts"):
            c = cum[f"{behavior} ({measure})"]
            b = binned[f"{behavior} ({measure})"]
            for j in range(c.shape[1]):
                last_cum = c.iloc[:, j].dropna().iloc[-1]
                total_binned = b.iloc[:, j].dropna().sum()
                assert last_cum == pytest.approx(total_binned)
                col = f"{behavior} total (seconds)" if measure == "seconds" else f"{behavior} bouts"
                assert summary[col].iloc[j] == pytest.approx(last_cum)

    # bout spanning the bin edge (animal 1) is counted once, in the bin where it started
    bouts = binned["Scratch (bouts)"]
    assert bouts.iloc[0, 0] == 2 and bouts.iloc[1, 0] == 0


def test_bin_width_setting_changes_row_labels(dataset):
    data, out, state = dataset
    paths, _ = pipeline.run_and_export(state, Settings(bin_minutes=2.5), data, out)
    binned = pd.read_excel(next(p for p in paths if "Binned" in p.name), sheet_name="Scratch (bouts)", index_col=0)
    assert binned.index[0] == "0-2.5 min" and binned.index[1] == "2.5-5 min"


def test_run_info_records_grouping_and_overrides(dataset):
    data, out, state = dataset
    state.set_group([state.recordings[1]], "override!")
    paths, _ = pipeline.run_and_export(state, Settings(), data, out)
    info = pd.read_excel(paths[0], sheet_name="Run info", header=None)
    text = " ".join(str(v) for v in info.values.ravel())
    assert "5HT umol/site" in text and "override!" in text and "Frame rate" in text


def test_unassigned_recordings_block_the_run_with_a_clear_message(dataset):
    data, out, state = dataset
    state.set_selected([])
    with pytest.raises(io.DataError) as err:
        pipeline.run_and_export(state, Settings(), data, out)
    assert "no group" in str(err.value)


def test_nothing_selected_message(dataset):
    data, out, state = dataset
    state.set_included(state.recordings, False)
    with pytest.raises(io.DataError) as err:
        pipeline.run_and_export(state, Settings(), data, out)
    assert "No recordings are selected" in str(err.value)


def test_one_bad_file_does_not_stop_the_batch(dataset):
    data, out, state = dataset
    bad = state.recordings[0].csv_path
    bad.write_text("frame,prob_scratch\n0,0.5\n")        # missing most columns
    paths, warnings = pipeline.run_and_export(state, Settings(), data, out)
    assert any("Skipped" in w and "prob_locomotion" in w for w in warnings)
    assert paths


def test_csv_export_option(dataset):
    data, out, state = dataset
    pipeline.run_and_export(state, Settings(export_csv=True), data, out)
    csvs = list(out.rglob("*.csv"))
    assert len(csvs) == 8 * 2 + 1       # 4 behaviors x 2 measures x (cumulative, binned) + summary


def test_extra_behaviors_can_be_selected(dataset):
    data, out, state = dataset
    paths, _ = pipeline.run_and_export(state, Settings(behaviors=["rear", "scratch"]), data, out)
    sheets = pd.read_excel(next(p for p in paths if "Binned" in p.name), sheet_name=None)
    assert "Rear (seconds)" in sheets and "Groom (seconds)" not in sheets
