"""The machine-readable spec must not drift from the code."""

import json
from dataclasses import asdict
from pathlib import Path

from bb_ethos import __version__
from bb_ethos.core.settings import Settings

SPEC = json.loads((Path(__file__).resolve().parents[1] / "spec" / "bb_ethos.spec.json").read_text(encoding="utf-8"))


def test_spec_version_matches_app():
    assert SPEC["app"]["version"] == __version__


def test_spec_setting_defaults_match_code():
    defaults = asdict(Settings())
    for name, entry in SPEC["settings"].items():
        if name.startswith("$") or name == "persisted_in":
            continue
        assert name in defaults, f"spec lists unknown setting {name}"
        assert entry["default"] == defaults[name], name
    assert set(defaults) == {n for n in SPEC["settings"] if not n.startswith("$") and n != "persisted_in"}


def test_spec_cli_flags_exist():
    from bb_ethos import cli
    source = Path(cli.__file__).read_text(encoding="utf-8")
    flags = SPEC["cli"]["common_flags"] + SPEC["cli"]["run_flags"]
    for flag in flags:
        assert flag.split()[0] in source, flag
