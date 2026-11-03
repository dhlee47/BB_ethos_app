"""Remember settings and last-used folders between launches."""

import json
import os
from pathlib import Path

from ..core.settings import Settings


SCHEMA = 3      # v2: behaviors and group ordering defaults; v3: adds the distance settings


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "BB_ethos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file() -> Path:
    return config_dir() / "settings.json"


# Before the rename (typo fix) the app stored its settings under this folder name. It is read
# once, when no settings exist under the current name yet, so nothing resets for existing users.
LEGACY_DIR_NAME = "BB_ethose"


def _legacy_file() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / LEGACY_DIR_NAME / "settings.json"


def load() -> dict:
    """Return {"settings": Settings, "last_folder": str, "output_folder": str}."""
    data = {}
    for candidate in (_file(), _legacy_file()):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            continue
    saved = dict(data.get("settings", {}))
    if (data.get("schema") or 0) < 2:
        # settings written by an older version: take the new defaults for what changed
        saved.pop("behaviors", None)
        saved.pop("alphabetical_groups", None)
    return {
        "settings": Settings.from_dict(saved),
        "last_folder": data.get("last_folder", ""),
        "output_folder": data.get("output_folder", ""),
    }


def save(settings: Settings, last_folder: str, output_folder: str):
    payload = {"schema": SCHEMA, "settings": settings.to_dict(), "last_folder": last_folder, "output_folder": output_folder}
    try:
        _file().write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass            # not being able to remember settings must never break the app
