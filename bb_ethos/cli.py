"""Headless interface (same engine as the window): for scripting and testing.

    python -m bb_ethos cli groups  <folder>
    python -m bb_ethos cli run     <folder> [--out DIR] [--group-by VAR ...] [--grouping FILE.csv]
                                    [--threshold 0.95] [--fps 45] [--bin-minutes 5] [--step 1]
                                    [--behaviors locomotion groom ...] [--csv]
                                    [--no-distance] [--px-per-mm 9.3] [--distance-unit cm|px]
"""

import argparse
import sys
from pathlib import Path

from .core import io, pipeline
from .core.grouping import GroupingState
from .core.settings import Settings, default_behaviors


def _load(folder: Path, group_by, grouping_file):
    recs, warnings = io.find_recordings(folder)
    if not recs:
        raise io.DataError(f"No infer_labels_probs.csv found under {folder}.")
    table = io.load_summaries(folder)
    warnings += io.attach_summary(recs, table)
    state = GroupingState(recs, table.variables if table else [])
    state.alphabetical = Settings().alphabetical_groups
    if group_by is not None:
        unknown = [v for v in group_by if v not in state.chip_variables()]
        if unknown:
            raise io.DataError(f"Unknown variable(s): {', '.join(unknown)}. "
                               f"Available: {', '.join(state.chip_variables())}.")
        state.set_selected(group_by)
    if grouping_file:
        report = state.load_csv(Path(grouping_file))
        print(f"Loaded grouping: {report['matched']} matched, {report['unmatched']} not found.")
    return state, warnings


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(prog="bb_ethos cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("groups", "run"):
        p = sub.add_parser(name)
        p.add_argument("folder")
        p.add_argument("--group-by", nargs="*", default=None, help="variables to group by (default: all informative)")
        p.add_argument("--grouping", default=None, help="saved grouping CSV to apply")
    run = sub.choices["run"]
    run.add_argument("--out", default=None)
    run.add_argument("--fps", type=float, default=45.0)
    run.add_argument("--threshold", type=float, default=0.95)
    run.add_argument("--bin-minutes", type=float, default=5.0)
    run.add_argument("--step", type=float, default=1.0)
    run.add_argument("--behaviors", nargs="*", default=None)
    run.add_argument("--csv", action="store_true")
    run.add_argument("--no-distance", action="store_true", help="skip distance traveled (features.h5)")
    run.add_argument("--px-per-mm", type=float, default=9.3)
    run.add_argument("--distance-unit", choices=["cm", "px"], default="cm")
    args = parser.parse_args(argv)

    try:
        folder = Path(args.folder)
        state, warnings = _load(folder, args.group_by, args.grouping)
        for w in warnings:
            print("note:", w)
        if args.command == "groups":
            print(f"Group by: {', '.join(state.selected_vars) or '(nothing)'}")
            for rec in state.recordings:
                flag = " [manual]" if state.is_manual(rec) else ""
                print(f"  {rec.capture_text:20s} {rec.animal_id:8s} -> {state.group_of(rec) or '(no group)'}{flag}")
            for g, n in state.groups_summary():
                print(f"{g}: {n}")
            return 0

        kwargs = dict(fps=args.fps, default_threshold=args.threshold, bin_minutes=args.bin_minutes,
                      step_seconds=args.step, export_csv=args.csv,
                      distance_enabled=not args.no_distance, pixels_per_mm=args.px_per_mm,
                      distance_unit=args.distance_unit)
        if args.behaviors:
            kwargs["behaviors"] = args.behaviors
        else:
            kwargs["behaviors"] = default_behaviors(io.read_behavior_names(state.recordings[0].csv_path))
        settings = Settings(**kwargs)
        out = Path(args.out) if args.out else folder        # default: the data folder
        paths, run_warnings = pipeline.run_and_export(
            state, settings, folder, out,
            progress=lambda d, t, n: print(f"  [{d}/{t}] {n}"), warnings=warnings)
        for p in paths:
            print("wrote", p)
        for w in run_warnings:
            if w not in warnings:
                print("note:", w)
        return 0
    except io.DataError as exc:
        print("Error:", exc, file=sys.stderr)
        return 2
