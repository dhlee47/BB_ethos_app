# BackScratcher App — Minimal Version Spec (v1)

Status: DRAFT for review. Implementation to be done by Claude Code after sign-off.

## 1. Goal

A double-click Windows app that turns ethos inference output into
Prism-ready tables of scratch / lick / groom / locomotion **bouts** and
**seconds** — cumulative, binned, and total — with no command line, no Python
install, and no code edits per experiment. Replaces the ad-hoc scripts in
an earlier folder of one-off analysis scripts (`cum_scratch.py`, `bin_scratch.py`,
`ethos_*.py`) that had to be hand-edited for every new experiment.

Guiding principle: accessibility over scientific sophistication.

### Scope of "replace" (DECIDED)
"Replace" means the existing `blb_backscratcher` repo is ignored entirely.
In scope: everything downstream of `infer_labels_probs.csv` (behavior
quantification). Nothing from that repo (luminescence, spectrograms,
video-event extraction, model code) is carried over or touched.

Development happens locally in a new folder; a shared repo comes later.

## 2. Users and constraints

- Lab members who do not use a terminal. They plot in GraphPad Prism.
- Windows. Data may sit on a local drive OR on a shared network volume, reached
  either as a UNC path (`\\<server>\<share>\...`) or as a mapped drive letter.
  The app must not depend on any particular drive letter.
- Recordings vary: 30 min, 45 min, 3 h, and lengths that are not a multiple
  of the bin size (e.g. 477,285 frames). Must all work in one batch.

## 3. Input and discovery

- User picks one folder. The app searches it recursively (depth <= 4) for
  files named `infer_labels_probs.csv`. Each hit is one animal/recording.
  Works whether or not the `ethos/` parent is preserved, so locally copied
  data in different layouts still works.
- Animal name = name of the nearest parent folder that is not `ethos`.
  Duplicates get a numeric suffix and a warning.
- Required columns (by name): `prob_locomotion`, `prob_groom`, `prob_lick`,
  `prob_scratch`. Anything else ignored. Missing column -> plain-language
  error naming the file and column; that animal is skipped, others continue.
- Frame rate is a setting (default 45 fps). It is not stored in the CSV, so
  it must be user-visible and recorded in the output.
- Optional metadata: if `ethos_summary_*.csv` files exist in the chosen
  folder, they are loaded and joined to the recordings (see 4a). If none
  exist (e.g. locally copied data), the app falls back to the capture date,
  time and id parsed from the folder name and grouping is manual.

## 4. Groups (DECIDED: hybrid of automatic grouping and manual override)

Group names are NEVER inferred from a hardcoded per-experiment map in code
(that was what needed code edits between experiments). Grouping is two
layers: an automatic layer computed from variables the user ticks, and a
manual layer of per-animal overrides that always wins.

### 4a. Recording identity and joining the summary file
- A recording's identity is (capture date, capture time, animal id). The
  animal id alone is NOT unique (in 260909 "4.2" appears under two capture
  times with different doses), so all three are shown in the table.
- Join recordings to summary rows on capture date + capture time (24 h,
  seconds) + the LEADING numeric id of the name (so `3.1_ID_iso`, `3-1-id-iso`
  and `3.1` all match id 3-1). Date/time/id are parsed from the folder name
  `<date>_<time>_<id...>`.
- A recording with no matching summary row is shown with Status "no summary
  row" and its variable cells blank; it can still be grouped by hand and is
  never silently dropped.
- Variables = every `PV:` column in the summary files (names shown without
  the `PV:` prefix), plus Capture date, Capture time and Animal id as
  optional pseudo-variables. Columns that are constant across all animals
  are hidden by default.

### 4b. Automatic layer ("Group by")
- A row of chips, one per variable. Ticking one or more variables sets
  group = the combination (intersection) of their values, e.g. Compound +
  Dose -> one group per distinct (Compound, Dose) pair.
- Auto label is generated from the values, e.g. `Compound A + Dose 0.25`
  (variable name and value, joined with " + "); single variable -> `Dose 0.1`.
- Ticking only "Animal id" gives one group per animal. Ticking nothing
  leaves the Group column empty for fully manual grouping.
- The group list with counts updates live as chips are toggled.

### 4c. Manual layer (overrides)
- Any Group cell can be edited by typing. An edited cell is flagged manual
  (distinct color + "manual" tag), persists when the ticked variables change,
  and has a per-row "reset to auto" control plus a global "Reset all to auto".
- Bulk helpers: paste a column of group names from Excel into the Group
  column; select rows -> "Set group for selected".
- The Use checkbox excludes a recording from the run without deleting it.

### 4d. Cleanup
- A groups strip lists each group with its count. Clicking a name renames
  it for every member (rename is stored as manual overrides on those rows).
  Two groups given the same name merge into one.

### 4e. Save / load and reproducibility
- "Save grouping" / "Load grouping" write/read a small CSV: recording
  identity, ticked variables, group, and an `is_manual` flag. Loading
  matches on recording identity so it works on another copy of the data.
- The ticked variables and a list of manual overrides are written to the
  Run info sheet of every output workbook.

### 4f. Output ordering
- Output columns are ordered by group (order of first appearance in the
  table, with an alphabetical toggle), then by capture time, then animal id,
  so each group is a contiguous block (pastes cleanly into Prism grouped
  tables as replicate subcolumns).

## 5. Metric definitions (the contract)

Behaviors: locomotion, groom, lick, scratch.

- Frame is "on" for a behavior if its probability > threshold. Threshold is
  a setting per behavior, default 0.95 for all (DECIDED: conservative; the
  same threshold defines both seconds and bouts).
- Bout = maximal run of consecutive "on" frames. No minimum length and no
  gap merging in v1.
- Seconds = on-frames / fps. Minutes only appear in bin labels and the
  recording-length column. No frame counts anywhere in outputs.
- A bout is attributed to the time of its FIRST frame (for cumulative bouts
  and for binned bouts).

### 5a. Cumulative (downsampled after cumulating)
- Computed at full frame resolution first, then sampled.
- Downsample interval is a setting, default 1 s.
- Row for time t (t = 0, step, 2*step, ...) = cumulative value over the
  first t seconds of recording (t = 0 row is 0). Time axis in seconds.
- Two tables per behavior: cumulative seconds, cumulative bouts.
- Shorter recordings are blank (not zero) past their end.

### 5b. Binned
- Bin width is a setting in minutes, default 5.
- Two tables per behavior: seconds-in-bin, bouts-started-in-bin. Row labels
  like `0-5 min`.
- A final partial bin is kept, counted over the data that exists, and its
  true duration is noted in the Run info sheet. Blank beyond the end of a
  recording.

### 5c. Summary (one row per animal)
Columns: Group, Animal, Recording length (min), then for each behavior:
Total seconds, Total bouts, Mean bout length (s), Median bout length (s),
Percent of recording time. Total seconds / bouts must equal the last
cumulative value and the sum of the bins (tested).

## 6. Outputs

DECIDED: one workbook per analysis type, written to a user-chosen output
folder (default: inside the data folder if writable, otherwise Documents),
named `<datafolder>_<type>_<YYYYMMDD-HHMM>.xlsx`. Optional "also export
CSVs" checkbox.

Workbooks:
1. `Cumulative` — one sheet per behavior and measure, e.g.
   `Scratch (seconds)`, `Scratch (bouts)`, ... (8 sheets).
2. `Binned` — same sheet scheme, one row per bin (8 sheets).
3. `Summary` — section 5c, plus a `Run info` sheet: software version,
   date/time, input folder, fps, thresholds, downsample interval, bin width,
   per-animal source file path, frame count, duration, and any
   warnings/skips. (Run info is also appended to the other two workbooks so
   each file is self-describing.)

Interpretation note: "one workbook per unit" was read as one workbook per
analysis type (cumulative / binned / summary), with seconds and bouts as
separate sheets inside. Revisit if a different split was intended.

Every table: first column is time (seconds, or bin label); row 1 of the
data columns is the group name (repeated per animal in the group); animal
order matches the Summary sheet. Units are stated in every sheet name or
column header (seconds / bouts / min).

## 7. User interface (v1) — DECIDED: "table first" layout (option C)

The animal table is the main view; settings are tucked into a one-line
summary. Single window, top to bottom:

1. Folder bar: current data folder path + [Change folder].
2. "Group by" chip row (section 4b) with a hint line.
3. Animal table, one row per recording. Columns: Use (checkbox), Animal,
   Capture (date + time), one column per visible variable (section 4a),
   Group (auto or manual styling, section 4c), Length (recording duration,
   e.g. "30 min", "2 h 57 min"), Status (Ready / no summary row / missing
   column / etc.). Rows are sortable; the Group column accepts typing and
   pasting.
4. Groups strip (section 4d): each group with its count; click to rename.
5. Settings strip, one line, read-only summary: "45 fps, threshold 0.95,
   5 min bins, 1 s steps" + [Edit]. [Edit] opens a small dialog: frame rate,
   threshold (per behavior, collapsed under "Advanced"), bin width (min),
   downsample interval (s), behaviors to include, output folder, optional
   CSV export. Defaults: 45 fps, 0.95, 5 min, 1 s, all four behaviors.
6. Bottom bar: "N of M selected", output folder, [Run]. While running: a
   progress bar with the current animal's name and [Cancel]. On completion:
   [Open output folder].

Extra controls live in a menu rather than on screen: Save/Load grouping,
Reset all to auto, About (shows version).

Settings and last-used folders persist between launches. Errors are shown in
plain language, never a stack trace (the full trace goes to a log file next
to the output). Run is never disabled without a stated reason: with no
recordings selected or no Group values, it explains what is missing.

Toolkit: PySide6 (Qt). Chosen over Tkinter because the editable table with
paste-from-Excel is central to the workflow. Cost: larger bundle (~150-250
MB). Acceptable.

## 8. Architecture

New project folder `backscratcher_app/` (separate from the cookiecutter repo):

    backscratcher_app/
      core/        pure functions, no GUI, unit-tested
        io.py        discovery, CSV loading (usecols = 4 prob columns only)
        grouping.py  recording identity, summary-file join, auto groups from
                     ticked variables, manual overrides, rename/merge,
                     save/load grouping (pure logic, no GUI)
        metrics.py   on-frame mask, run-length bouts, cumulative, binned, summary
        tables.py    assemble group-ordered tables
        export.py    xlsx (openpyxl) and csv writers, Run info
      gui/         PySide6 window + worker thread
      cli.py       thin headless entry point (same core) for power users / tests
      tests/
      build/       PyInstaller spec, version stamp
      README.md    one page for labmates with screenshots

- Reuse and consolidate the existing, already-verified logic from
  `ethos_common.py` (run-length encoding, bout counting per bin, ceil-based
  bin count). Do not reimplement from scratch without tests.
- Loading runs in a worker thread; the UI never freezes. Each file is read
  once (all four columns in a single pass). Network reads are retried once on
  transient errors; a locked/unreadable file skips that animal with a
  warning rather than aborting the batch.
- Dependencies: numpy, pandas, openpyxl, PySide6. (No matplotlib in v1.)
- Packaging: PyInstaller, one-folder build zipped for distribution (more
  reliable than one-file, starts faster). Filename carries the version.
  Labmates are told to copy the folder to their own machine rather than run
  it from the share.

## 9. Acceptance tests (golden data already exists)

Compare against three real recording sessions whose outputs were already produced
and hand-checked by the scripts this app replaces. Sessions are referred to by
capture date only; the recordings are not public, and the tests read their
location from an environment variable (see `tests/test_realdata.py`):

1. 261007 (16 animals, 30 min): with threshold 0.95, binned seconds x 45 =
   existing `5min_<behavior>.csv` frame counts, exactly.
2. 261007 / 260909 / 260916: with threshold 0.9, binned bouts =
   existing `5min_<scratch|groom>_bout_counts_thresh0.90_*.csv`, exactly.
3. 260916 (3 h; the `6-x` animals are 477,285 frames = not a multiple of
   5 min): mixed lengths in one batch; partial last bin kept; shorter
   columns blank past the end, not zero.
4. Consistency: for every animal and behavior, last cumulative value ==
   Summary total seconds == sum of binned seconds; likewise bouts.
5. Synthetic unit tests: bout at start/end of file, bout spanning a bin
   edge (counted once, in the bin where it starts), all-off and all-on
   signals, non-default fps / bin width / downsample interval.
6. Grouping (real data, no GUI needed):
   - 261007: ticking the single dose variable yields 4 groups of 4.
   - 260909: ticking the two treatment variables yields the same 5
     combinations found earlier (8, 8, 8, 8, 4); animal id "4.2" under two
     capture times stays two separate recordings.
   - 260916: folder `3-1-id-iso` matches summary name `3.1_ID_iso`; the
     untreated and vehicle animals share identical variables and only
     separate via manual override; the override survives toggling a chip,
     and "reset to auto" restores the computed group.
   - Renaming two groups to one name merges them; saving and reloading a
     grouping on a copy of the data reproduces the same groups.
   - A recording with no summary row appears with Status "no summary row"
     and is still runnable once given a group.
7. Smoke test of the built .exe on a machine with no Python, reading from
   both a local copy and a UNC path.

## 10. Non-goals (v1)

Plotting (they use Prism); statistics; distance traveled (no position data
in these folders); hindpaw luminescence / spectrograms; video scratch-event
extraction; model-label (argmax / `pred_idx`) mode; minimum bout duration or
gap merging; auto-update; macOS/Linux builds.

## 11. Decisions and open items

Decided: scope = ignore blb_backscratcher; default threshold 0.95 for
everything; one workbook per analysis type; local development first (repo
and distribution later); UI layout = option C (table first); grouping =
hybrid of tick-the-variables automatic layer and per-animal manual override
(section 4).

Still open:
- Cumulative time definition: "first t seconds" (proposed) replaces the
  earlier sample-at-frame-index-t convention; values shift by <= 1 frame
  (<= 1/45 s). Assumed OK unless objected to.
- Hosting location and who owns rebuilds when the ethos output format
  changes: deferred.

## 12. Implementation notes (v1.0.0)

Built as `BB_ethos_app/` (package `bb_ethos`). Differences from, and additions to, the text above:

- **Behaviors are generic.** Any `prob_<name>` column in the ethos file can be analysed. Default
  (after first user test): all of them except `others`, i.e. not_moving, locomotion, rear, groom,
  lick, scratch, resolved per folder until the user changes the selection.
- **Cumulative axis:** rows run from t = 0 to ceil(duration / step) so the last value always equals
  the recording total (a 477,285-frame recording ends at t = 10,607 s). Matches the old convention
  to within one frame (1/45 s).
- **Length column** is filled in the background by counting rows without parsing the file.
- **Group order:** alphabetical by default (Settings toggle); each group
  chip has *Move earlier / later* (right-click) for a custom order (e.g. control first).
- **Renaming a group** is stored as manual overrides on its members (so they keep the new name when
  the ticked variables change).
- **Drag and drop** a folder onto the window; the folder dialog opens at the last-used folder.
- Output files are named `<folder>_<Cumulative|Binned|Summary>_<YYYYMMDD-HHMM>.xlsx`; a `Run info`
  sheet is appended to all three.
- Headless interface: `python -m bb_ethos cli groups|run ...` (same engine as the window).

### Verification
- 57 unit/GUI tests pass without network access (synthetic data, offscreen Qt).
- Real-data acceptance (`BB_REALDATA=1`): 20 pass, 5 skipped, 0 fail. The new engine reproduces the
  earlier 5-minute frame counts (0.95) for 261007 and 260909 exactly, the 260916 groom/lick counts,
  the earlier bout counts (0.9) for 261007 and 260916, and agrees with the earlier cumulative
  convention to within 1/45 s. Skips: three earlier output files that were edited after they were
  generated (260916 `5min_locomotion.csv`, `5min_scratch.csv`; 260909 scratch bout counts) and two
  groom-bout files that were never produced.
- Joins on real data: 261007 16/16, 260916 16/16 (incl. `3.1_ID_iso` ~ `3-1-id-iso`), 260909 36/36
  (ids reused across captures stay separate).
- Timing: 16 three-hour recordings (about 560 MB over the network) export in about 75 s.

### Not in v1 (candidates for v1.1)
- Per-bout lengths (for bout-length histograms in Prism) are computed but not exported; the Summary
  has mean and median only.
- No app icon, code signing, or auto-update (Windows SmartScreen may warn on first run).
- Rule-based labelling ("both treatment variables = 0 -> untreated") and per-group colors.

### Distribution (decided: portable folder, not a PyInstaller .exe)
On the lab's managed Windows machines Microsoft Defender for Endpoint (tamper-protected) refused
access to the freshly built, unsigned PyInstaller `BB_ethos.exe`, so it could not be run or even
read. The app is therefore distributed as `BB_ethos_v<version>.zip`: a folder with the official
embeddable Python (signed by the Python Software Foundation), the app and its libraries in
`python\Lib\site-packages`, `Start BB ethos.bat` (starts `pythonw.exe -m bb_ethos`), a variant
that shows errors, and a README. Built by `build\build_portable.py` (125 MB zip, 336 MB unpacked).
Tested on the build machine: signature of `pythonw.exe` valid; `--smoke-test` passes with it; the
zip unpacked into a path containing spaces, the launcher opened the window ("BB ethos v1.0.0",
responding), and a launch with the 261007 folder loaded 16 recordings from the network share.
Not yet tested: other labmates' machines (their policies may differ), running from a network path.
A startup failure shows a message box and writes `%APPDATA%\BB_ethos\startup_error.log`.

### Changes after the first hands-on test (v1.0.0)
1. Results default to the **data folder** (not a subfolder); Documents is the fallback if it is not writable.
2. Behaviors default to **all except `others`**; a user's own selection is remembered (`behaviors_customized`).
3. Frame rate, threshold, bin width, cumulative step and per-behavior thresholds moved under a collapsed
   **Advanced** section of Settings. The one-line settings summary in the main window still shows them.
4. **Alphabetical group order is on by default** (natural sort: "0" < "0.1" < "0.3" < "1").
5. Colors echo the internal web tool these users already work in (forest green #2B5F51, teal #57B6B3, plum #993366 on pale
   mint #F1F8F8): green banner, Run button and ticked chips; teal tint for automatic groups; plum for
   hand-set groups; red only for "needs a group". Text stays dark for legibility.
- The settings file is versioned (schema 2). Older saved settings keep their parameters but take the
  new defaults for behaviors and group order.
