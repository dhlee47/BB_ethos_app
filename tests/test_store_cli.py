import json

import pytest

from bb_ethos import cli
from bb_ethos.core.settings import Settings, default_behaviors
from bb_ethos.gui import store

from helpers import write_recording, write_summary


@pytest.fixture
def appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    return tmp_path / "appdata" / "BB_ethos"


def test_new_defaults():
    s = Settings()
    assert s.alphabetical_groups is True and s.behaviors_customized is False
    assert default_behaviors(["not_moving", "locomotion", "others"]) == ["not_moving", "locomotion"]
    assert default_behaviors(["others"]) == ["others"]       # never an empty selection


def test_old_settings_file_takes_the_new_defaults(appdata):
    appdata.mkdir(parents=True)
    (appdata / "settings.json").write_text(json.dumps({
        "settings": {"fps": 30.0, "behaviors": ["scratch"], "alphabetical_groups": False, "bin_minutes": 10.0},
        "last_folder": "X:/data"}))
    saved = store.load()
    s = saved["settings"]
    assert s.alphabetical_groups is True and not s.behaviors_customized      # new defaults win
    assert s.fps == 30.0 and s.bin_minutes == 10.0                           # everything else is kept
    assert saved["last_folder"] == "X:/data"


def test_current_settings_file_roundtrips(appdata):
    s = Settings(behaviors=["scratch"], behaviors_customized=True, alphabetical_groups=False, fps=50.0)
    store.save(s, "X:/data", "X:/out")
    saved = store.load()
    assert saved["settings"].behaviors == ["scratch"] and saved["settings"].behaviors_customized
    assert saved["settings"].alphabetical_groups is False and saved["settings"].fps == 50.0
    assert saved["output_folder"] == "X:/out"


def test_cli_defaults_to_the_data_folder_and_all_behaviors_but_others(tmp_path, capsys):
    data = tmp_path / "d"
    for i, dose in zip(range(1, 4), [1, 0, 1]):
        write_recording(data, f"2026-10-07_22-52-43_{i}", 100, {"scratch": [(10, 20)]})
    write_summary(data, "ethos_summary_x.csv", [
        (str(i), "2026-10-07", "10:52:43 PM", {"Dose (mg)": str(d)})
        for i, d in zip(range(1, 4), [1, 0, 1])], ["Dose (mg)"])
    assert cli.main(["run", str(data)]) == 0
    out = capsys.readouterr().out
    assert sorted(p.name.split("_")[1] for p in data.glob("*.xlsx")) == ["Binned", "Cumulative", "Summary"]
    import pandas as pd

    sheets = pd.read_excel(next(data.glob("*_Summary_*.xlsx")), sheet_name=None)
    assert "Others total (seconds)" not in sheets["Summary"].columns and "Rear total (seconds)" in sheets["Summary"].columns
    assert list(sheets["Summary"]["Group"])[0] == "Dose 0 mg"          # alphabetical: 0 before 1


def test_settings_saved_under_the_old_app_name_are_carried_over(appdata):
    legacy = appdata.parent / store.LEGACY_DIR_NAME
    legacy.mkdir(parents=True)
    (legacy / "settings.json").write_text(json.dumps({
        "schema": 2, "settings": {"fps": 60.0, "behaviors": ["scratch"], "behaviors_customized": True},
        "last_folder": "X:/data", "output_folder": "X:/out"}))
    saved = store.load()                                  # nothing under the new name yet
    assert saved["settings"].fps == 60.0 and saved["settings"].behaviors == ["scratch"]
    assert saved["last_folder"] == "X:/data" and saved["output_folder"] == "X:/out"
    store.save(saved["settings"], "X:/data", "X:/out")    # from now on it lives under the new name
    assert (appdata / "settings.json").exists()
    assert store.load()["settings"].fps == 60.0
