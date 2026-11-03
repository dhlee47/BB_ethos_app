import pytest

from bb_ethos.core import grouping, io

from helpers import write_recording, write_summary


# ---------------------------------------------------------------- identity

def test_normalize_and_parse():
    assert io.normalize_id("3.1_ID_iso") == "3-1"
    assert io.normalize_id("3-1-id-iso") == "3-1"
    assert io.normalize_id("5-4-vehicle") == "5-4"
    assert io.normalize_id("13") == "13"
    assert io.parse_folder_name("2026-10-07_22-52-43_1") == ("2026-10-07", "22:52:43", "1")
    assert io.parse_folder_name("2026-09-16_20-23-39_3-1-id-iso") == ("2026-09-16", "20:23:39", "3-1")
    assert io.parse_folder_name("my_mouse_7") == (None, None, "my_mouse_7")


def test_natural_sort_of_ids():
    ids = ["10", "2", "1", "3-10", "3-2"]
    assert sorted(ids, key=io.natural_key) == ["1", "2", "3-2", "3-10", "10"]


# --------------------------------------------------------------- discovery

def test_find_recordings_with_and_without_ethos_folder(tmp_path):
    write_recording(tmp_path, "2026-10-07_22-52-43_1", 100, {})
    write_recording(tmp_path, "2026-10-07_22-52-43_2", 100, {}, with_ethos=False)
    write_recording(tmp_path / "nested" / "deeper", "2026-10-07_22-52-43_3", 100, {})
    (tmp_path / "empty_folder").mkdir()
    recs, warnings = io.find_recordings(tmp_path)
    assert [r.animal_id for r in recs] == ["1", "2", "3"]
    assert warnings == []


def test_find_recordings_respects_depth_and_stops_inside_recordings(tmp_path):
    deep = tmp_path / "a" / "b" / "c" / "d" / "e"
    write_recording(deep, "2026-10-07_22-52-43_9", 100, {})
    recs, _ = io.find_recordings(tmp_path)
    assert recs == []                       # deeper than the search limit


def test_duplicate_identity_gets_suffix_and_warning(tmp_path):
    write_recording(tmp_path / "x", "2026-10-07_22-52-43_1", 50, {})
    write_recording(tmp_path / "y", "2026-10-07_22-52-43_1", 50, {})
    recs, warnings = io.find_recordings(tmp_path)
    assert len(recs) == 2 and len({r.key for r in recs}) == 2
    assert warnings


def test_count_frames_matches_rows(tmp_path):
    path = write_recording(tmp_path, "2026-10-07_22-52-43_1", 1234, {})
    assert io.count_frames(path) == 1234


def test_missing_column_error_names_file_and_column(tmp_path):
    path = write_recording(tmp_path, "2026-10-07_22-52-43_1", 50, {})
    with pytest.raises(io.DataError) as err:
        io.load_probabilities(path, ["scratch", "wiggle"])
    assert "prob_wiggle" in str(err.value) and "infer_labels_probs.csv" in str(err.value)


def test_behaviors_are_discovered_from_columns(tmp_path):
    path = write_recording(tmp_path, "2026-10-07_22-52-43_1", 50, {})
    assert "rear" in io.read_behavior_names(path)


# ----------------------------------------------------------- summary + groups

@pytest.fixture
def dose_dataset(tmp_path):
    """Two captures that REUSE animal id 4-2 with different IL-31 doses (like 260909)."""
    for cap, ids in (("2026-09-09_21-18-54", ["4-1", "4-2"]), ("2026-09-09_22-07-02", ["4-1", "4-2"])):
        for i in ids:
            write_recording(tmp_path, f"{cap}_{i}", 50, {})
    write_summary(tmp_path, "ethos_summary_a.csv", [
        ("4.1", "2026-09-09", "09:18:54 PM", {"IL-31 (mpk)": "1", "CQ (mg)": "0"}),
        ("4.2", "2026-09-09", "09:18:54 PM", {"IL-31 (mpk)": "1", "CQ (mg)": "0"}),
        ("4.1", "2026-09-09", "10:07:02 PM", {"IL-31 (mpk)": "0.25", "CQ (mg)": "0"}),
        ("4.2", "2026-09-09", "10:07:02 PM", {"IL-31 (mpk)": "0.25", "CQ (mg)": "0"}),
    ], ["IL-31 (mpk)", "CQ (mg)"])
    recs, _ = io.find_recordings(tmp_path)
    table = io.load_summaries(tmp_path)
    io.attach_summary(recs, table)
    return recs, table


def test_same_animal_id_in_two_captures_stays_separate(dose_dataset):
    recs, table = dose_dataset
    assert len({r.key for r in recs}) == 4
    state = grouping.GroupingState(recs, table.variables)
    groups = dict(state.groups_summary())
    assert groups == {"IL-31 1 mpk": 2, "IL-31 0.25 mpk": 2}   # constant CQ is hidden, not grouped


def test_constant_variables_are_hidden(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    assert state.variables == ["IL-31 (mpk)"] and state.hidden_variables == ["CQ (mg)"]


def test_intersection_of_two_variables(tmp_path):
    for i, folder in enumerate(["2026-01-01_10-00-00_1", "2026-01-01_10-00-00_2",
                                "2026-01-01_10-00-00_3", "2026-01-01_10-00-00_4"]):
        write_recording(tmp_path, folder, 50, {})
    write_summary(tmp_path, "ethos_summary_x.csv", [
        ("1", "2026-01-01", "10:00:00 AM", {"IL-31 (mpk)": "0", "CQ (mg)": "0"}),
        ("2", "2026-01-01", "10:00:00 AM", {"IL-31 (mpk)": "0.5", "CQ (mg)": "0"}),
        ("3", "2026-01-01", "10:00:00 AM", {"IL-31 (mpk)": "0", "CQ (mg)": "0.2"}),
        ("4", "2026-01-01", "10:00:00 AM", {"IL-31 (mpk)": "0.5", "CQ (mg)": "0.2"}),
    ], ["IL-31 (mpk)", "CQ (mg)"])
    recs, _ = io.find_recordings(tmp_path)
    io.attach_summary(recs, io.load_summaries(tmp_path))
    state = grouping.GroupingState(recs, ["IL-31 (mpk)", "CQ (mg)"])
    assert len(state.groups_summary()) == 4
    assert state.group_of(recs[3]) == "IL-31 0.5 mpk + CQ 0.2 mg"
    state.toggle_variable("CQ (mg)", False)
    assert [g for g, _ in state.groups_summary()] == ["IL-31 0 mpk", "IL-31 0.5 mpk"]


def test_summary_name_matches_folder_with_suffix(tmp_path):
    write_recording(tmp_path, "2026-09-16_20-23-39_3-1-id-iso", 50, {})
    write_summary(tmp_path, "ethos_summary_x.csv",
                  [("3.1_ID_iso", "2026-09-16", "08:23:39 PM", {"IL-31 (mpk)": "0.5"})], ["IL-31 (mpk)"])
    recs, _ = io.find_recordings(tmp_path)
    io.attach_summary(recs, io.load_summaries(tmp_path))
    assert recs[0].has_summary and recs[0].variables["IL-31 (mpk)"] == "0.5"


def test_unmatched_recording_is_flagged_not_dropped(tmp_path):
    for i in ("1", "2", "3"):
        write_recording(tmp_path, f"2026-09-16_20-23-39_{i}", 50, {})
    write_summary(tmp_path, "ethos_summary_x.csv",
                  [("1", "2026-09-16", "08:23:39 PM", {"Dose": "1"}),
                   ("2", "2026-09-16", "08:23:39 PM", {"Dose": "2"})], ["Dose"])
    recs, _ = io.find_recordings(tmp_path)
    warnings = io.attach_summary(recs, io.load_summaries(tmp_path))
    assert [r.status for r in recs] == ["Ready", "Ready", "no summary row"]
    assert warnings
    state = grouping.GroupingState(recs, ["Dose"])
    assert [r.animal_id for r in state.unassigned()] == ["3"]
    state.set_group([recs[2]], "manual group")
    assert state.unassigned() == []


def test_override_survives_chip_toggle_and_reset(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    target = recs[0]
    auto = state.group_of(target)
    state.set_group([target], "sc vehicle")
    assert state.group_of(target) == "sc vehicle" and state.is_manual(target)
    state.toggle_variable("IL-31 (mpk)", False)
    state.toggle_variable("IL-31 (mpk)", True)
    assert state.group_of(target) == "sc vehicle"
    state.reset([target])
    assert state.group_of(target) == auto and not state.is_manual(target)


def test_no_variables_means_fully_manual_and_animal_id_grouping(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    state.set_selected([])
    assert len(state.unassigned()) == 4
    state.set_selected(["Animal id"])
    labels = {state.group_of(r) for r in recs}
    assert labels == {"Animal 4-1", "Animal 4-2"}      # same id in two captures -> same group


def test_identity_variables_split_by_capture(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    state.set_selected(["Capture time", "Animal id"])
    assert len({state.group_of(r) for r in recs}) == 4


def test_rename_and_merge(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    state.rename_group("IL-31 1 mpk", "high")
    state.rename_group("IL-31 0.25 mpk", "high")
    assert state.groups_summary() == [("high", 4)]


def test_group_order_and_alphabetical(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    first = [g for g, _ in state.groups_summary()]
    state.move_group(first[1], -1)
    assert [g for g, _ in state.groups_summary()] == [first[1], first[0]]
    state.alphabetical = True
    assert [g for g, _ in state.groups_summary()] == sorted(first, key=io.natural_key)


def test_ordered_recordings_are_contiguous_blocks(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    groups = [state.group_of(r) for r in state.ordered_recordings()]
    assert groups == sorted(groups, key=groups.index)           # each group appears as one run
    assert len(groups) == 4


def test_use_checkbox_excludes_recordings(dose_dataset):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    state.set_included(recs[:2], False)
    assert len(state.ordered_recordings()) == 2


def test_save_and_load_grouping_roundtrip(dose_dataset, tmp_path):
    recs, table = dose_dataset
    state = grouping.GroupingState(recs, table.variables)
    state.set_group([recs[0]], "custom")
    state.set_included([recs[1]], False)
    state.set_selected(["IL-31 (mpk)", "Capture date"])
    path = tmp_path / "grouping.csv"
    state.save_csv(path)

    fresh = grouping.GroupingState(recs, table.variables)
    report = fresh.load_csv(path)
    assert report == {"matched": 4, "unmatched": 0}
    assert fresh.selected_vars == ["IL-31 (mpk)", "Capture date"]
    assert fresh.group_of(recs[0]) == "custom" and fresh.is_manual(recs[0])
    assert not fresh.is_included(recs[1])
    assert [fresh.group_of(r) for r in recs] == [state.group_of(r) for r in recs]
