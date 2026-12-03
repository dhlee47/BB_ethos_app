"""Grouping recordings: automatic layer + manual overrides (SPEC section 4).

Layer 1 (automatic): the user ticks variables; a recording's group is the
combination of its values for those variables.
Layer 2 (manual): any recording's group can be overridden by hand. An
override always wins, survives changes to the ticked variables, and can be
reset to the automatic value.
"""

import csv
import re
from pathlib import Path

from .io import Recording, natural_key

# Pseudo-variables available even when there is no summary file.
PSEUDO_VARIABLES = ["Capture date", "Capture time", "Animal id"]

_UNIT_PAREN = re.compile(r"^(.*?)\s*\(([^)]*)\)\s*$")


def split_name_unit(variable: str):
    """Split a summary-file column name into its label and its unit, so the unit can be shown
    next to the value instead of inside the variable's name.

    'Compound (mpk)' -> ('Compound', 'mpk');  'Dose umol/site' -> ('Dose', 'umol/site')."""
    m = _UNIT_PAREN.match(variable)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    parts = variable.split()
    if len(parts) > 1 and "/" in parts[-1]:
        return " ".join(parts[:-1]), parts[-1]
    return variable, ""


def _label_part(variable: str, value: str) -> str:
    if variable == "Animal id":
        return f"Animal {value}"
    if variable in ("Capture date", "Capture time"):
        return value
    name, unit = split_name_unit(variable)
    return f"{name} {value}" + (f" {unit}" if unit else "")


class GroupingState:
    def __init__(self, recordings: list, summary_variables: list | None = None):
        self.recordings: list[Recording] = sorted(recordings, key=lambda r: r.sort_key)
        all_summary = list(summary_variables or [])
        # constant summary variables carry no grouping information: hide them
        self.variables = [
            v for v in all_summary
            if len({r.variables.get(v, "") for r in self.recordings if r.has_summary}) > 1
        ]
        self.hidden_variables = [v for v in all_summary if v not in self.variables]
        self.selected_vars: list[str] = list(self.variables)   # default: all informative variables
        self.included: dict = {}
        self.overrides: dict = {}
        self.group_order: list[str] = []
        self.alphabetical = False

    # ------------------------------------------------------------ variables
    def chip_variables(self) -> list:
        return self.variables + PSEUDO_VARIABLES

    def set_selected(self, names: list):
        order = self.chip_variables()
        self.selected_vars = [v for v in order if v in set(names)]

    def toggle_variable(self, name: str, on: bool):
        names = set(self.selected_vars)
        (names.add if on else names.discard)(name)
        self.set_selected(list(names))

    # --------------------------------------------------------------- groups
    def _value(self, rec: Recording, variable: str):
        if variable == "Capture date":
            return rec.capture_date or ""
        if variable == "Capture time":
            return rec.capture_time or ""
        if variable == "Animal id":
            return rec.animal_id
        return rec.variables.get(variable, "") if rec.has_summary else ""

    def auto_group_of(self, rec: Recording) -> str:
        if not self.selected_vars:
            return ""
        parts = []
        for variable in self.selected_vars:
            value = self._value(rec, variable)
            if value == "":
                return ""                       # missing information: needs a manual group
            parts.append(_label_part(variable, value))
        return " + ".join(parts)

    def is_manual(self, rec: Recording) -> bool:
        return rec.key in self.overrides

    def group_of(self, rec: Recording) -> str:
        return self.overrides.get(rec.key, self.auto_group_of(rec))

    def is_included(self, rec: Recording) -> bool:
        return self.included.get(rec.key, True)

    def set_included(self, recs: list, on: bool):
        for rec in recs:
            self.included[rec.key] = bool(on)

    def set_group(self, recs: list, name: str):
        """Manual override. An empty name clears the override instead."""
        name = name.strip()
        for rec in recs:
            if name:
                self.overrides[rec.key] = name
            else:
                self.overrides.pop(rec.key, None)

    def reset(self, recs: list):
        for rec in recs:
            self.overrides.pop(rec.key, None)

    def reset_all(self):
        self.overrides.clear()

    def rename_group(self, old: str, new: str):
        """Relabel every recording currently in `old` (same name merges groups)."""
        new = new.strip()
        if not new or new == old:
            return
        members = [r for r in self.recordings if self.group_of(r) == old]
        self.set_group(members, new)
        self.group_order = [new if g == old else g for g in self.group_order]
        seen, deduped = set(), []
        for g in self.group_order:
            if g not in seen:
                seen.add(g)
                deduped.append(g)
        self.group_order = deduped

    # ------------------------------------------------------------- ordering
    def ordered_groups(self) -> list:
        """Group names (non-empty, among included recordings) in output order."""
        first_seen = []
        for rec in self.recordings:
            g = self.group_of(rec)
            if g and self.is_included(rec) and g not in first_seen:
                first_seen.append(g)
        if self.alphabetical:
            rest = sorted(first_seen, key=natural_key)
            custom = []
        else:
            custom = [g for g in self.group_order if g in first_seen]
            rest = [g for g in first_seen if g not in custom]
        return custom + rest

    def move_group(self, name: str, delta: int):
        order = self.ordered_groups()
        if name not in order:
            return
        i = order.index(name)
        j = max(0, min(len(order) - 1, i + delta))
        order.insert(j, order.pop(i))
        self.group_order = order
        self.alphabetical = False

    def groups_summary(self) -> list:
        """[(group, count of included recordings)] in output order."""
        counts = {}
        for rec in self.recordings:
            g = self.group_of(rec)
            if g and self.is_included(rec):
                counts[g] = counts.get(g, 0) + 1
        return [(g, counts[g]) for g in self.ordered_groups()]

    def unassigned(self) -> list:
        return [r for r in self.recordings if self.is_included(r) and not self.group_of(r)]

    def ordered_recordings(self) -> list:
        """Included, assigned recordings: by group order, then capture time, then id."""
        rank = {g: i for i, g in enumerate(self.ordered_groups())}
        chosen = [r for r in self.recordings if self.is_included(r) and self.group_of(r)]
        return sorted(chosen, key=lambda r: (rank[self.group_of(r)], r.sort_key))

    def manual_overrides_text(self) -> list:
        by_key = {r.key: r for r in self.recordings}
        out = []
        for key, group in self.overrides.items():
            rec = by_key.get(key)
            label = f"{rec.capture_text} animal {rec.animal_id}" if rec else "/".join(key)
            out.append(f"{label}: {group}")
        return sorted(out)

    # ----------------------------------------------------------- save / load
    FIELDS = ["capture_date", "capture_time", "animal_id", "group", "is_manual", "use", "group_by"]

    def save_csv(self, path: Path):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=self.FIELDS)
            writer.writeheader()
            group_by = "|".join(self.selected_vars)
            for rec in self.recordings:
                writer.writerow({
                    "capture_date": rec.capture_date or "", "capture_time": rec.capture_time or "",
                    "animal_id": rec.animal_id, "group": self.group_of(rec),
                    "is_manual": int(self.is_manual(rec)), "use": int(self.is_included(rec)),
                    "group_by": group_by,
                })

    def load_csv(self, path: Path) -> dict:
        """Apply a saved grouping to the recordings that match. Returns a report."""
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        by_key = {r.key: r for r in self.recordings}
        matched, unmatched = 0, 0
        group_by = None
        for row in rows:
            key = (row.get("capture_date", ""), row.get("capture_time", ""), row.get("animal_id", ""))
            if group_by is None and row.get("group_by") is not None:
                group_by = [v for v in row["group_by"].split("|") if v]
            rec = by_key.get(key)
            if rec is None:
                unmatched += 1
                continue
            matched += 1
            if str(row.get("is_manual", "0")) in ("1", "True", "true"):
                self.overrides[rec.key] = row["group"]
            else:
                self.overrides.pop(rec.key, None)
            self.included[rec.key] = str(row.get("use", "1")) not in ("0", "False", "false")
        if group_by is not None:
            self.set_selected([v for v in group_by if v in self.chip_variables()])
        return {"matched": matched, "unmatched": unmatched}
