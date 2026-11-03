"""GUI behavior, driven without a screen (blocking mode: background jobs run inline)."""

import pandas as pd
import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from bb_ethos.gui.main_window import MainWindow

from helpers import write_recording, write_summary

BIN = 13500


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dataset(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    for i in range(1, 5):
        write_recording(data, f"2026-10-07_22-52-43_{i}", BIN, {"scratch": [(100 * i, 40)]})
    write_summary(data, "ethos_summary_x.csv", [
        (str(i), "2026-10-07", "10:52:43 PM", {"5HT umol/site": str(dose)})
        for i, dose in zip(range(1, 5), [0, 0.1, 0, 0.1])], ["5HT umol/site"])
    return data


@pytest.fixture
def window(qapp, dataset, tmp_path):
    win = MainWindow(blocking=True, load_saved=False)
    win.output_folder = str(tmp_path / "out")
    messages = []
    win.info = lambda t, m: messages.append(("info", m))
    win.warn = lambda t, m: messages.append(("warn", m))
    win.error = lambda t, m: messages.append(("error", m))
    win.messages = messages
    win.load_folder(str(dataset))
    return win


def group_texts(win):
    return [win.model.data(win.model.index(r, win.model.group_column)) for r in range(win.model.rowCount())]


def test_folder_loads_and_groups_from_summary(window):
    assert window.model.rowCount() == 4
    assert group_texts(window) == ["5HT 0 umol/site", "5HT 0.1 umol/site"] * 2
    assert [g for g, _ in window.state.groups_summary()] == ["5HT 0 umol/site", "5HT 0.1 umol/site"]
    assert "Length" in window.model.columns and window.model.columns[-1] == "Status"


def test_length_column_is_filled(window):
    col = window.model.columns.index("Length")
    assert window.model.data(window.model.index(0, col)) == "5 min"


def test_chip_toggle_changes_groups_and_manual_edit_survives(window):
    model = window.model
    gcol = model.group_column
    assert model.setData(model.index(0, gcol), "sc vehicle")
    assert model.data(model.index(0, gcol)) == "sc vehicle"
    # toggle the variable chip off and on: manual edit is kept, others follow the ticks
    window._toggle_variable("5HT umol/site", False)
    assert model.data(model.index(0, gcol)) == "sc vehicle"
    assert model.data(model.index(1, gcol)) == ""
    window._toggle_variable("5HT umol/site", True)
    assert model.data(model.index(1, gcol)) == "5HT 0.1 umol/site"
    # background color marks manual vs automatic
    manual_bg = model.data(model.index(0, gcol), Qt.ItemDataRole.BackgroundRole)
    auto_bg = model.data(model.index(1, gcol), Qt.ItemDataRole.BackgroundRole)
    assert manual_bg != auto_bg


def test_empty_edit_resets_to_automatic(window):
    model = window.model
    gcol = model.group_column
    model.setData(model.index(0, gcol), "custom")
    model.setData(model.index(0, gcol), "")
    assert model.data(model.index(0, gcol)) == "5HT 0 umol/site"


def test_rename_merges_groups(window):
    window.state.rename_group("5HT 0 umol/site", "5HT 0.1 umol/site")
    window.model.refresh_all()
    assert len(window.state.groups_summary()) == 1


def test_use_checkbox(window):
    model = window.model
    ucol = model.columns.index("Use")
    model.setData(model.index(0, ucol), Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
    assert window.count_label.text() == "3 of 4 selected"
    assert model.data(model.index(0, model.columns.index("Status"))) == "Not used"


def test_bulk_set_and_reset(window):
    window.model.set_groups([(0, "A"), (1, "A")])
    assert group_texts(window)[:2] == ["A", "A"]
    window.model.reset_rows([0, 1])
    assert group_texts(window)[:2] == ["5HT 0 umol/site", "5HT 0.1 umol/site"]


def test_run_is_blocked_when_a_recording_has_no_group(window):
    window.state.set_selected([])                  # no variables ticked: nothing has a group
    window.model.refresh_all()
    window.run()
    kind, text = window.messages[-1]
    assert kind == "warn" and "no group yet" in text
    assert not list((window.output_folder and __import__("pathlib").Path(window.output_folder)).glob("*.xlsx")) \
        if __import__("pathlib").Path(window.output_folder).exists() else True


def test_run_writes_three_workbooks(window, tmp_path):
    window.run()
    out = tmp_path / "out"
    names = sorted(p.name.split("_")[1] for p in out.glob("*.xlsx"))
    assert names == ["Binned", "Cumulative", "Summary"]
    assert window.open_btn.isVisibleTo(window) or window.status_label.text().startswith("Done")
    summary = pd.read_excel(next(out.glob("*_Summary_*.xlsx")), sheet_name="Summary")
    assert list(summary["Group"]) == ["5HT 0 umol/site"] * 2 + ["5HT 0.1 umol/site"] * 2


def test_save_and_reload_grouping_through_the_window(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    window.model.set_groups([(2, "custom")])
    path = tmp_path / "g.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))
    window.save_grouping()
    window.reset_all()
    assert "custom" not in group_texts(window)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    window.load_grouping()
    assert group_texts(window)[2] == "custom"


def test_paste_a_column_from_excel(window, qapp):
    view = window.table
    proxy = view.model()
    gcol = window.model.group_column
    view.selectionModel().select(proxy.index(0, gcol), view.selectionModel().SelectionFlag.Select)
    qapp.clipboard().setText("A\nB\nC\nD\n")
    view.paste()
    assert group_texts(window) == ["A", "B", "C", "D"]
    window.reset_all()
    # a single pasted value fills every selected Group cell
    view.clearSelection()
    view.selectionModel().select(proxy.index(1, gcol), view.selectionModel().SelectionFlag.Select)
    view.selectionModel().select(proxy.index(3, gcol), view.selectionModel().SelectionFlag.Select)
    qapp.clipboard().setText("Z")
    view.paste()
    texts = group_texts(window)
    assert texts[1] == "Z" and texts[3] == "Z" and texts[0] != "Z"


def test_paste_outside_group_column_does_nothing(window, qapp):
    view = window.table
    view.selectionModel().select(view.model().index(0, 1), view.selectionModel().SelectionFlag.Select)
    qapp.clipboard().setText("X")
    before = group_texts(window)
    view.paste()
    assert group_texts(window) == before and "Group column" in window.status_label.text()


def test_folder_with_nothing_in_it_explains_itself(qapp, tmp_path):
    win = MainWindow(blocking=True, load_saved=False)
    msgs = []
    win.warn = lambda t, m: msgs.append(m)
    win.load_folder(str(tmp_path))
    assert msgs and "infer_labels_probs.csv" in msgs[0] and win.state is None


def test_no_summary_file_means_manual_grouping(qapp, tmp_path):
    data = tmp_path / "d"
    for i in (1, 2):
        write_recording(data, f"2026-10-07_22-52-43_{i}", 100, {})
    win = MainWindow(blocking=True, load_saved=False)
    win.warn = win.info = win.error = lambda t, m: None
    win.load_folder(str(data))
    assert group_texts(win) == ["", ""]
    assert "type each animal" in win.status_label.text().lower()
    win.model.set_groups([(0, "a"), (1, "b")])
    assert [g for g, _ in win.state.groups_summary()] == ["a", "b"]


def test_settings_dialog_roundtrip(window):
    from bb_ethos.gui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window.settings, window.available_behaviors, "", "", window)
    dialog.bin_minutes.setValue(10)
    dialog.threshold.setValue(0.9)
    dialog.behavior_checks["scratch"].setChecked(False)
    new = dialog.result_settings()
    assert new.bin_minutes == 10 and new.default_threshold == 0.9 and "scratch" not in new.behaviors
    dialog.per_behavior_box.setChecked(True)
    dialog.behavior_thresholds["groom"].setValue(0.8)
    assert dialog.result_settings().thresholds == {"groom": 0.8}


# ------------------------------------------------------------ v1.0 defaults (user notes)

def test_results_default_to_the_data_folder(qapp, dataset):
    win = MainWindow(blocking=True, load_saved=False)
    win.warn = win.info = win.error = lambda t, m: None
    win.load_folder(str(dataset))
    assert win.output_folder == ""
    assert win.resolve_output_dir() == dataset
    win.run()
    assert sorted(p.name.split("_")[1] for p in dataset.glob("*.xlsx")) == ["Binned", "Cumulative", "Summary"]
    assert "the data folder" in win.out_label.text()


def test_behaviors_default_to_all_except_others(window):
    assert window.settings.behaviors == ["not_moving", "locomotion", "rear", "groom", "lick", "scratch"]
    assert "others" not in window.settings.behaviors and not window.settings.behaviors_customized


def test_customized_behaviors_are_kept_for_the_next_folder(window, dataset):
    from bb_ethos.gui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window.settings, window.available_behaviors, "", str(dataset), window)
    for b in ("not_moving", "rear"):
        dialog.behavior_checks[b].setChecked(False)
    window.settings = dialog.result_settings()
    assert window.settings.behaviors_customized
    window.load_folder(str(dataset))
    assert window.settings.behaviors == ["locomotion", "groom", "lick", "scratch"]


def test_choosing_the_default_set_is_not_a_customization(window, dataset):
    from bb_ethos.gui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window.settings, window.available_behaviors, "", str(dataset), window)
    assert not dialog.result_settings().behaviors_customized


def test_advanced_parameters_are_collapsed_until_asked_for(window):
    from bb_ethos.gui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window.settings, window.available_behaviors, "", "", window)
    dialog.show()
    assert not dialog.advanced.isVisible()
    assert not dialog.fps.isVisible() and not dialog.bin_minutes.isVisible()
    assert dialog.export_csv.isVisible() and dialog.alphabetical.isVisible()
    dialog.advanced_toggle.setChecked(True)
    assert dialog.advanced.isVisible() and dialog.fps.isVisible() and dialog.bin_minutes.isVisible()
    dialog.close()


def test_reset_to_defaults_restores_behaviors_and_ordering(window):
    from bb_ethos.gui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window.settings, window.available_behaviors, "x", "", window)
    dialog.behavior_checks["rear"].setChecked(False)
    dialog.alphabetical.setChecked(False)
    dialog._reset()
    s = dialog.result_settings()
    assert "rear" in s.behaviors and "others" not in s.behaviors and s.alphabetical_groups
    assert dialog.result_output_folder() == ""


def test_groups_are_alphabetical_by_default(qapp, tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    for i, dose in zip(range(1, 5), [1, 0.3, 0, 0.1]):         # first appearance is NOT sorted
        write_recording(data, f"2026-10-07_22-52-43_{i}", 100, {})
    write_summary(data, "ethos_summary_x.csv", [
        (str(i), "2026-10-07", "10:52:43 PM", {"5HT umol/site": str(d)})
        for i, d in zip(range(1, 5), [1, 0.3, 0, 0.1])], ["5HT umol/site"])
    win = MainWindow(blocking=True, load_saved=False)
    win.warn = win.info = win.error = lambda t, m: None
    win.load_folder(str(data))
    assert [g for g, _ in win.state.groups_summary()] == [
        "5HT 0 umol/site", "5HT 0.1 umol/site", "5HT 0.3 umol/site", "5HT 1 umol/site"]
    win.settings.alphabetical_groups = False
    win.state.alphabetical = False
    assert [g for g, _ in win.state.groups_summary()][0] == "5HT 1 umol/site"


def test_banner_is_present(window):
    assert window.findChild(type(window.status_label), "bannerTitle").text() == "BB ethos"
