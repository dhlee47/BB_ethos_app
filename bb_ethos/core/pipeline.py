"""Run the analysis over many recordings (thread pool, cancellable)."""

from concurrent.futures import ThreadPoolExecutor, as_completed

from . import export, io, metrics
from .settings import Settings


class Cancelled(Exception):
    pass


def analyze_recording(rec: io.Recording, settings: Settings) -> metrics.RecordingResult:
    probs = io.load_probabilities(rec.csv_path, list(settings.behaviors))
    result = metrics.analyze_probabilities(probs, settings)
    rec.n_frames = result.n_frames
    if settings.distance_enabled:
        _add_distance(rec, result, settings)
    return result


def _add_distance(rec: io.Recording, result: metrics.RecordingResult, settings: Settings):
    """Distance never fails the recording: problems become a note (and a warning in Run info)."""
    if rec.features_path is None:
        result.distance_note = "no features.h5 beside the ethos folder"
        return
    try:
        x, y, fps_in_file = io.load_centroid(rec.features_path)
    except io.DataError as exc:
        result.distance_note = str(exc)
        return
    result.distance = metrics.compute_distance(x, y, settings, fps_in_file)
    notes = []
    if fps_in_file is not None and abs(fps_in_file - settings.fps) > 1e-6:
        notes.append(f"features.h5 says {fps_in_file:g} fps but the setting is {settings.fps:g} fps")
    if abs(len(x) - result.n_frames) > 1:
        notes.append(f"features.h5 has {len(x)} frames, the ethos file {result.n_frames}")
    result.distance_note = "; ".join(notes)


def analyze_all(recordings: list, settings: Settings, progress=None, should_cancel=None,
                max_workers: int = 3):
    """Analyze each recording. Returns (results by key, errors by key).

    progress(done, total, name) is called from the calling thread after each
    recording finishes. A recording that fails is reported in `errors` and
    does not stop the others.
    """
    results, errors = {}, {}
    total = len(recordings)
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = {pool.submit(analyze_recording, rec, settings): rec for rec in recordings}
        try:
            for fut in as_completed(futures):
                if should_cancel and should_cancel():
                    raise Cancelled()
                rec = futures[fut]
                try:
                    results[rec.key] = fut.result()
                except io.DataError as exc:
                    errors[rec.key] = str(exc)
                except Exception as exc:  # unexpected: keep going, report it
                    errors[rec.key] = f"Unexpected problem with {rec.folder_name}: {exc}"
                done += 1
                if progress:
                    progress(done, total, rec.folder_name)
        except Cancelled:
            for f in futures:
                f.cancel()
            raise
    return results, errors


def run_and_export(grouping, settings: Settings, input_folder, out_dir, progress=None,
                   should_cancel=None, warnings=None):
    """Analyze the grouping's included recordings and write the workbooks.

    Returns (written paths, warnings). Raises DataError for problems the user
    must fix (nothing selected, unassigned groups, every recording failed).
    """
    problems = settings.validate()
    if problems:
        raise io.DataError(" ".join(problems))
    ordered = grouping.ordered_recordings()
    unassigned = grouping.unassigned()
    if unassigned:
        names = ", ".join(r.folder_name for r in unassigned[:5])
        more = "" if len(unassigned) <= 5 else f" and {len(unassigned) - 5} more"
        raise io.DataError(f"{len(unassigned)} selected recording(s) have no group yet: {names}{more}. "
                           f"Type a group name for them, or untick Use.")
    if not ordered:
        raise io.DataError("No recordings are selected. Tick Use for at least one recording.")

    warnings = list(warnings or [])
    results, errors = analyze_all(ordered, settings, progress, should_cancel)
    for rec in ordered:
        if rec.key in errors:
            warnings.append(f"Skipped {rec.folder_name}: {errors[rec.key]}")
    items = [(grouping.group_of(r), r, results[r.key]) for r in ordered if r.key in results]
    if settings.distance_enabled and any(r.distance is not None for _, _, r in items):
        for _, rec, res in items:
            if res.distance_note:
                warnings.append(f"Distance, {rec.folder_name}: {res.distance_note}.")
    if not items:
        raise io.DataError("None of the selected recordings could be read. " + " ".join(errors.values()))
    paths = export.write_outputs(items, settings, grouping, input_folder, out_dir, warnings)
    return paths, warnings
