# BB ethos — Distance traveled (v1.1) Spec

Status: IMPLEMENTED in v1.1.0 (section 5c's proposed "% frames without animal detection" column was left out, open item 3). Extends `SPEC.md` (v1.0.0); read that first. Sections here that
say "unchanged" leave the v1 behavior as it is. Implementation to follow after sign-off.

## 1. Goal

Add an optional **Distance traveled** measurement, as a function of time, to the existing
outputs: cumulative distance, distance per time bin, and per-animal totals in the Summary.
It is computed from the animal's centroid in `features.h5` whenever that file is available,
and it is simply left out for animals that do not have one. The existing behavior analysis is
not changed in any way.

Guiding principle (unchanged): accessibility over scientific sophistication.

## 2. Findings from the sample files (inspected 2026-10-30)

Sample: one recording folder from a DeepLabCut tracking run,
`<session>/<capture-timestamp>/` (not public; inspected locally).

| File | Contents | Use |
|---|---|---|
| `tracking.h5` | Raw keypoint table (`df_with_missing/table`, 54,000 rows x 171 values, PyTables format). Needs `pytables` to parse, no named columns without it. | **Not used.** |
| `features.h5` | One top-level group named by a UUID. Per-frame 1-D datasets, 54,000 long: `centroid_x`, `centroid_y` (float32, pixels), `animal_detection` (bool), plus ~50 other features. Scalars: `fps` (45), `frame_count`, `frame_size` (512). | **Used**: `centroid_x`, `centroid_y`; `fps` and `frame_count` for sanity checks. |

Observations that drive the design:
- 54,000 frames at 45 fps = 20 min. No NaNs in the centroid.
- Frame-to-frame centroid steps are small and clean (max about 25 px, none above 50 px).
  Total path for this animal = about 86,100 px.
- `displacement_px` is **not** a per-step distance (it sums to about 717,000 px; it looks like
  distance from a reference point). `distance_delta` is in different units and is not used.
  Distance is computed from the centroid coordinates directly.
- `animal_detection` is False on about 16% of frames; the centroid is still filled in there.
- The UUID group name is not stable, so it is never hardcoded.

## 3. Decisions (from the interview)

| Topic | Decision |
|---|---|
| Source file | `features.h5` (not `tracking.h5`) |
| Where it lives | **Beside the `ethos` folder**, i.e. `<animal folder>\features.h5`, next to `<animal folder>\ethos\`. No other location is searched. |
| Undetected frames | **Count as-is**: the centroid is used in every frame, no gap handling |
| Calibration | **9.3 px per mm** (user-supplied; slight barrel distortion is ignored in v1.1). A setting; recorded in Run info. |
| Outputs | **Cumulative + binned + Summary** (no per-bin speed sheet) |
| UI | A **"Distance traveled" checkbox in Settings** |
| Animals without the file | Behaviors still run for all; distance is blank for them with a warning (section 7) |

## 4. Input and discovery

- During the existing recursive search, for every recording found, check for
  `features.h5` in the same animal folder as the `ethos` folder (case-insensitive file name).
  When `infer_labels_probs.csv` sits directly in the animal folder (no `ethos` subfolder,
  which v1 allows), `features.h5` is looked for in that same folder.
- A new field on the recording, `features_path` (None if absent). The animal table gets a
  small status note, "no features.h5", only when the user has switched Distance on. It never
  blocks a run.
- Read with `h5py` (new dependency). Only `centroid_x`, `centroid_y` and the scalar `fps` and
  `frame_count` are read; the file is opened read-only and the ~50 other datasets are not touched.
- The measurement group is the file's single top-level group, found by looking for the one
  that contains `centroid_x`. If there is none, the animal is skipped for distance with:
  "`features.h5` has no centroid_x / centroid_y".
- A locked or unreadable file is retried once (as for the CSV) and then skipped for
  distance only, with a warning. The behavior results for that animal are kept.

## 5. Metric definitions (the contract)

Let frames be numbered 0 ... N-1 with centroid (x_i, y_i).

- **Step** s_i = sqrt((x_i - x_{i-1})^2 + (y_i - y_{i-1})^2) for i = 1 ... N-1, in pixels.
  There are N-1 steps. Step i is attributed to **frame i** (the frame where the step ends).
- **Total distance** = sum of all steps, converted to the output unit (below).
- Frames with `animal_detection` False are included like any other frame (decided).
  No smoothing, no speed cap, no minimum-movement threshold in v1.1.
- **Time base:** the app's fps setting (default 45), as for behaviors. If the file's `fps`
  differs from the setting, a warning is added to Run info; the setting still wins.

### 5a. Cumulative distance
- Same time axis as the other cumulative sheets: t = 0, step, 2*step, ... up to
  ceil(duration / step), sampled after cumulating at full frame resolution.
- Value at time t = sum of the steps attributed to frames < round(t * fps), i.e. the distance
  covered in the first t seconds. The t = 0 row is 0. The last row equals the total.
- Blank (not zero) past the end of a shorter recording.
- Sheet: `Distance (cm)` (or `Distance (px)`, section 5d).

### 5b. Binned distance
- Same bins as the other binned sheets (width from the existing setting, default 5 min,
  labels like `0-5 min`). Value = sum of the steps attributed to frames inside the bin.
- Final partial bin counted over the data that exists; blank beyond the end of the recording.
- Consistency (tested): last cumulative value = Summary total = sum of the bins.
  Because step i is attributed to frame i, this holds with the cumulative definition above.

### 5c. Summary columns (appended after the behavior columns)
- `Distance total (cm)`
- `Distance mean speed (cm/s)` = total distance / recording duration
- `Frames without animal detection (%)` — **proposed addition**, informational only, so the
  user can see how much of the distance rests on filled-in positions. Easy to drop if unwanted.

### 5d. Units
- Calibration setting `pixels_per_mm`, default **9.3**, under Advanced in Settings.
- Output unit setting, default **cm** (cm = px / (pixels_per_mm * 10)). Option for `px`
  (then calibration is not applied and the sheet is named `Distance (px)`).
- The unit is in every sheet name and Summary column header. Both settings are written to
  Run info.

## 6. Outputs

Changes to the three workbooks, only when Distance is switched on and at least one selected
animal has a usable `features.h5`:

| Workbook | Addition |
|---|---|
| `Cumulative` | One new sheet `Distance (cm)`, after the behavior sheets |
| `Binned` | One new sheet `Distance (cm)`, after the behavior sheets |
| `Summary` | The columns in section 5c |
| All three | Run info gains: Distance traveled (on/off), pixels per mm, unit, animals without features.h5, per-animal `features.h5` path, and the definition text for distance |

Layout rules are unchanged: first column is time or bin label, row 1 holds the group name
repeated per animal, columns are ordered by group, animal order matches Summary. Animals
without distance data keep their column (blank) so every sheet has the same columns.
Optional CSV export includes the new sheets.

## 7. User interface

- **Settings dialog:** a "Distance traveled" checkbox (main section, not Advanced).
  - Default **on** when the loaded folder has at least one `features.h5`; the choice is
    remembered like the other settings once the user changes it.
  - Disabled, with a one-line reason, when no recording in the folder has a `features.h5`
    ("No features.h5 found beside the ethos folders in this folder").
  - Under Advanced: pixels per mm (9.3) and Output unit (cm / px).
- **Settings summary strip** (main window) gains "distance on, 9.3 px/mm, cm" when on.
- **Animal table:** a Status note "no features.h5" for affected rows when Distance is on.
- **Run:** progress is unchanged. After the run, the message lists animals that had no
  distance data (the same warnings go to Run info). Distance never aborts a run.
- Settings schema is bumped (3); older settings files load with Distance defaults.

## 8. Architecture

- `core/io.py`: `find_features(animal_folder)`, `load_centroid(path)` returning
  `(x, y, fps_in_file)` with `DataError` messages worded for the user; `Recording.features_path`.
- `core/metrics.py`: `compute_distance(x, y, settings)` returns a `DistanceResult`
  (cumulative, binned, total, mean speed, % undetected) using the same step/bin helpers as
  behaviors; `RecordingResult.distance` is None when unavailable.
- `core/pipeline.py`: loads the centroid in the same worker task as the probabilities
  (one task per recording); a distance failure is recorded as a warning, not an error.
- `core/tables.py` / `export.py`: the sheets and columns above.
- `core/settings.py`: `distance_enabled`, `pixels_per_mm`, `distance_unit`; validation
  (calibration > 0).
- `cli.py`: `--distance/--no-distance`, `--px-per-mm`, `--distance-unit`.
- `requirements.txt`: add `h5py`. The portable build (`build\build_portable.py`) must bundle
  it; verified on the build machine that `pip install h5py` works on the venv's Python 3.14.
  Version bump to 1.1.0.

## 9. Acceptance tests

1. **Golden sample** (`261026_DLC\2026-10-26_22-25-23_1\features.h5`, needs the share):
   54,000 frames, total about 86,118 px (cm total = px / 93); cumulative last value = total.
2. **Consistency, every animal:** last cumulative = Summary total = sum of bins.
3. **Synthetic:** straight line at constant speed (known distance), stationary (0), a single
   jump, a recording whose length is not a multiple of the bin, non-default fps / bin width /
   step, N = 1 frame (0 distance, no crash).
4. **Mixed batch:** some animals without `features.h5` give blank columns plus a warning and
   do not change any behavior result (behavior outputs identical with Distance on or off).
5. **Bad files:** missing `centroid_y`, wrong group layout, zero-length arrays, unreadable
   file -> skipped for distance only, with a plain-language warning.
6. **Location:** found beside `ethos`, also when the CSV is directly in the animal folder;
   not found in a sibling `_DLC` tree.
7. **Settings:** checkbox default on/off by folder contents, disabled reason shown, older
   settings file loads, units `cm` and `px` give totals that differ by exactly the factor.
8. Smoke test of the portable build with `h5py` on a machine without Python.

## 10. Non-goals (v1.1)

Distance from `tracking.h5` or any keypoint other than the centroid; correction of barrel
distortion; smoothing or jitter filtering; handling of undetected frames (decided as-is);
speed-versus-time sheets and bout-style "moving" detection; velocity thresholds; arena zones
or center/periphery time; plotting.

## 11. Open items to confirm

1. **Calibration plausibility.** 9.3 px/mm makes the 512 px frame about 55 mm across, which is
   small for a mouse arena, though the centroid does move over roughly 410 x 380 px. The
   resulting total for the sample is about 9.3 m in 20 min. The value is used as given (it is
   only a setting); please confirm it is the correct number for this rig, or whether the
   `features.h5` coordinates are in a resized space.
2. Default output unit **cm** (vs mm or m). Totals in cm for 20 min are around 900.
3. Whether to keep the proposed "% frames without animal detection" Summary column.
4. Because step noise from a still but mis-tracked animal adds distance, a small
   minimum-movement filter may be wanted later; not in v1.1.
5. Frame-count mismatch between `features.h5` and the ethos CSV: proposed rule is that distance
   uses its own frame count and the difference is reported in Run info when it exceeds 1 frame.
   Confirm or tell me which file should define the length.
