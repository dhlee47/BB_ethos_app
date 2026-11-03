"""Qt model for the animal table (SPEC section 7, item 3)."""

import re

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor

AUTO_BG = QBrush(QColor("#E4F3F2"))
MANUAL_BG = QBrush(QColor("#F6E6EE"))
MISSING_BG = QBrush(QColor("#FCE8E6"))
DIM_FG = QBrush(QColor("#8A9692"))

SORT_ROLE = Qt.ItemDataRole.UserRole


def sort_text(text: str) -> str:
    """Natural-sort string: digits zero-padded so '10' sorts after '2'."""
    return "".join(f"{int(p):012d}" if p.isdigit() else p.lower() for p in re.split(r"(\d+)", str(text)))


def format_length(n_frames, fps) -> str:
    if n_frames is None:
        return "..."
    minutes = int(round(n_frames / fps / 60.0))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h" + (f" {rest} min" if rest else "")


class RecordingTableModel(QAbstractTableModel):
    changed = Signal()        # any grouping edit; the window refreshes chips/strip/counts

    FIXED_LEFT = ["Use", "Animal", "Capture"]
    FIXED_RIGHT = ["Group", "Length", "Status"]

    def __init__(self, state, fps: float = 45.0, parent=None):
        super().__init__(parent)
        self.state = state
        self.fps = fps
        self._rebuild_columns()

    # ------------------------------------------------------------- structure
    def _rebuild_columns(self):
        self.columns = self.FIXED_LEFT + list(self.state.variables) + self.FIXED_RIGHT

    def reset_structure(self):
        self.beginResetModel()
        self._rebuild_columns()
        self.endResetModel()

    @property
    def group_column(self) -> int:
        return self.columns.index("Group")

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.state.recordings)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def recording(self, row: int):
        return self.state.recordings[row]

    def row_of_key(self, key):
        for i, rec in enumerate(self.state.recordings):
            if rec.key == key:
                return i
        return -1

    # ----------------------------------------------------------------- data
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section]
        return None

    def status_text(self, rec) -> str:
        if not self.state.is_included(rec):
            return "Not used"
        if not self.state.group_of(rec):
            return "Needs a group"
        if getattr(self, "distance_on", False) and rec.features_path is None:
            return f"{rec.status}; no features.h5" if rec.status != "Ready" else "Ready (no features.h5)"
        return rec.status

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        rec = self.state.recordings[index.row()]
        name = self.columns[index.column()]
        used = self.state.is_included(rec)

        if name == "Use":
            if role == Qt.ItemDataRole.CheckStateRole:
                return Qt.CheckState.Checked if used else Qt.CheckState.Unchecked
            if role == SORT_ROLE:
                return int(used)
            return None

        if name == "Group":
            group = self.state.group_of(rec)
            if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
                return group
            if role == SORT_ROLE:
                return sort_text(group)
            if role == Qt.ItemDataRole.BackgroundRole and used:
                if not group:
                    return MISSING_BG
                return MANUAL_BG if self.state.is_manual(rec) else AUTO_BG
            if role == Qt.ItemDataRole.ToolTipRole:
                if self.state.is_manual(rec):
                    return "Set by hand. Right-click to reset to the automatic group."
                return "Automatic: from the variables ticked in Group by. Type to override."
            if role == Qt.ItemDataRole.ForegroundRole and not used:
                return DIM_FG
            return None

        if name == "Animal":
            value = rec.animal_id
        elif name == "Capture":
            value = rec.capture_text
        elif name == "Length":
            if role == SORT_ROLE:
                return rec.n_frames or 0
            value = format_length(rec.n_frames, self.fps)
        elif name == "Status":
            value = self.status_text(rec)
            if role == Qt.ItemDataRole.ForegroundRole and value not in ("Ready",):
                return DIM_FG if value == "Not used" else QBrush(QColor("#8E2A27"))
        else:                                              # a summary variable
            value = rec.variables.get(name, "") if rec.has_summary else ""

        if role == Qt.ItemDataRole.DisplayRole:
            return value
        if role == SORT_ROLE:
            return sort_text(value)
        if role == Qt.ItemDataRole.ForegroundRole and not used:
            return DIM_FG
        return None

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        name = self.columns[index.column()]
        if name == "Use":
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        elif name == "Group":
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid():
            return False
        rec = self.state.recordings[index.row()]
        name = self.columns[index.column()]
        if name == "Use" and role == Qt.ItemDataRole.CheckStateRole:
            self.state.set_included([rec], Qt.CheckState(value) == Qt.CheckState.Checked)
        elif name == "Group" and role == Qt.ItemDataRole.EditRole:
            self.state.set_group([rec], str(value))
        else:
            return False
        self._announce(index.row(), index.row())
        return True

    # ------------------------------------------------------- bulk operations
    def set_groups(self, pairs):
        """pairs: [(row, text)]; empty text resets that row to automatic."""
        for row, text in pairs:
            self.state.set_group([self.state.recordings[row]], text)
        if pairs:
            rows = [r for r, _ in pairs]
            self._announce(min(rows), max(rows))

    def reset_rows(self, rows):
        self.state.reset([self.state.recordings[r] for r in rows])
        if rows:
            self._announce(min(rows), max(rows))

    def set_used(self, rows, on: bool):
        self.state.set_included([self.state.recordings[r] for r in rows], on)
        if rows:
            self._announce(min(rows), max(rows))

    def refresh_all(self):
        """Group values changed everywhere (chips toggled, rename, reset all, load)."""
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))
        self.changed.emit()

    def set_length(self, key, frames: int):
        row = self.row_of_key(key)
        if row >= 0:
            self.state.recordings[row].n_frames = frames
            col = self.columns.index("Length")
            self.dataChanged.emit(self.index(row, col), self.index(row, col))

    def _announce(self, first_row: int, last_row: int):
        # group and status of other rows can change too (e.g. nothing else, but keep it simple)
        self.dataChanged.emit(self.index(first_row, 0), self.index(last_row, self.columnCount() - 1))
        self.changed.emit()
