# Ethogram to Prism

**Turn a behaviour classifier's frame-by-frame output into the Excel tables a scientist actually
plots — cumulative, binned and total seconds and bouts — with no command line and no code edits
between experiments.**

![Python](https://img.shields.io/badge/python-3.14-blue)
![GUI](https://img.shields.io/badge/GUI-PySide6-41cd52)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)
![Tests](https://img.shields.io/badge/tests-81%20passing-brightgreen)
![Version](https://img.shields.io/badge/version-1.1.0-informational)

![The main window after loading a folder of recordings](docs/img/03_manual_group.png)

*One row per recording. Group membership is computed from whatever variables you tick, and any
cell can be overridden by hand — the plum cell is a manual override, the red row is an animal
that has no group yet and is blocking the run rather than being silently dropped.*

[Who it's for](#who-its-for) · [Quick start](#quick-start) · [How it works](#how-it-works-step-by-step) ·
[What you get](#what-you-get) · [How it was validated](#how-it-was-validated) ·
[Example data](#example-data) · [Limits](#limits-and-non-goals) · [For developers](#for-developers)

> **About the screenshots.** They are generated from real-format example recordings — 12
> animals, 30 minutes each. Group names are left unlabelled (*Compound A*, *Dose 0.1*) rather
> than naming what was dosed; the app treats them as plain text either way.

---

## Who it's for

Behavioural scientists who run a pose-tracking classifier over hours of video, get a
frame-by-frame probability file per animal, and need **seconds and bouts per group, ready to
paste into GraphPad Prism**.

They do not use a terminal. That constraint drove every design decision here.

## What problem it solves

The thing this replaced was a folder of one-off Python scripts — `cum_scratch.py`,
`bin_scratch.py` and friends — where **the group assignments were hardcoded in the source**.
Every new experiment meant editing Python, which meant the one person who could edit Python was
a bottleneck for every analysis in the lab.

Three things had to be true to remove that bottleneck:

1. **Grouping must be data-driven, never hardcoded.** Groups are computed from whichever
   metadata variables the user ticks, combined automatically, with per-animal manual overrides
   that always win and survive re-ticking.
2. **Nothing may be silently dropped.** An animal missing from the metadata file is the normal
   case, not an exception. It shows up red, it blocks the run, and it tells you why.
3. **It must run on a locked-down lab machine with no Python.** See
   [distribution](#distribution-why-this-ships-as-a-folder-and-not-an-exe) — this turned out to
   be the hardest requirement of the three.

## Quick start

For users: unzip `BB_ethos_v<version>.zip` somewhere local and double-click
**`Start BB ethos.bat`**. No Python, no install, no admin rights.

From source:

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python run_app.py
```

Headless, same engine:

```bash
.venv\Scripts\python -m bb_ethos cli run <folder> --out <dir>
```

## How it works, step by step

### 1. Point it at a folder

![The empty start window](docs/img/01_start.png)

Choose (or drag in) the folder holding your animal folders. It searches up to four levels deep
for `infer_labels_probs.csv`; each hit is one recording. Local disk or network share, any drive
letter — the path is never assumed.

### 2. Check the table and define the groups

![The window after loading a folder](docs/img/02_loaded.png)

One row per recording, with the metadata joined on from the summary file. Recording identity is
**(capture date, capture time, animal id)** — not the animal id alone, because the same id
legitimately recurs across sessions with different treatments, and collapsing them would merge
two different animals.

The **Group by** chips are the core idea: tick the variables that define your groups and the
combinations are generated for you, with live counts. Tick two and you get their intersection.
Tick nothing and you group entirely by hand.

The red row is the point. That animal is not in the summary file, so the app cannot know its
group — so it says so, and **Run stays blocked** until you resolve it.

### 3. Override anything by hand

![A group typed by hand shows in plum](docs/img/03_manual_group.png)

Type into any Group cell and it turns plum: set by hand, and it keeps that value even if you
later change which chips are ticked. Select rows to set several at once, paste a column
straight from Excel, or click a group's name to rename it everywhere — giving two groups the
same name merges them.

Grouping can be saved and reloaded, matching on recording identity, so it works on a copy of
the data and makes a re-run reproducible.

### 4. Check the settings

![The Settings window](docs/img/04_settings.png)

Mostly leave them alone. The one that matters is **frame rate** — the classifier's output does
not record it, so if your recordings are not 45 fps, every number scales by that ratio. It is
deliberately surfaced in the one-line summary above Run rather than buried, and written into
every output file.

### 5. Run

![After a run](docs/img/05_done.png)

Progress per animal, a working Cancel that writes nothing, and then the output folder.

## What you get

Three Excel workbooks, named `<folder>_<type>_<date-time>.xlsx`:

| File | Sheets | Rows |
|---|---|---|
| `..._Cumulative_...xlsx` | one per behaviour, in seconds and in bouts | every 1 s (adjustable) |
| `..._Binned_...xlsx` | one per behaviour, in seconds and in bouts | one row per 5 min bin (adjustable) |
| `..._Summary_...xlsx` | one row per animal | totals, mean/median bout length, % of time |

![Layout of the Binned file](docs/img/06_binned_sheet.png)

Each data sheet puts the **group name in row 1**, repeated for every animal in that group, with
columns ordered group by group — so you select a block, copy, and paste into a Prism *grouped*
table and each group lands as replicate subcolumns. That layout is the entire point of the
output format.

![Layout of the Summary file](docs/img/07_summary_sheet.png)

Every workbook also carries a **Run info** sheet: version, settings, groups, manual overrides
and per-animal source paths, so any number can be traced back to the file it came from.

**Optional distance travelled.** Where an animal folder has a `features.h5` beside it, distance
is computed from the centroid track and added as its own sheet plus Summary columns. Animals
without one stay blank rather than blocking anything.

### How the numbers are defined

The definitions are the contract, so they are stated rather than implied:

- A **bout** is a run of consecutive frames above threshold, counted **at the time it starts** —
  so a bout crossing a bin edge is counted once, in the bin where it began.
- **Cumulative at time t** means the first *t* seconds. Its final value equals the Summary
  total, and the binned values sum to the same total. This is asserted in the tests, not
  assumed.
- Units are seconds, minutes and bouts. **There are no frame counts anywhere in the output**,
  because frame counts are the thing that silently breaks when the frame rate assumption is
  wrong.
- Recordings of different lengths batch together fine. A shorter one is **blank, not zero**,
  past its end — zero would be a measurement, and there isn't one.

## How it was validated

**1. It reproduces the analysis it replaced, number for number.** This is the strongest
evidence here. Three real recording sessions had already been analysed by the old scripts and
hand-checked. The rewrite re-derives them and asserts equality:

- binned seconds × 45 equal the old frame counts **exactly**, at threshold 0.95;
- binned bout counts equal the old bout counts **exactly**, at threshold 0.90;
- cumulative values agree with the earlier convention to within **1/45 s** — one frame, which is
  the known definitional change from "sample at frame 45k" to "the first t seconds".

Metadata joins were verified per session at **16/16, 16/16 and 36/36**, including a folder named
`3-1-id-iso` matching a summary row written `3.1_ID_iso`, and ids reused across two capture
times correctly staying separate recordings.

These recordings are not public, so the tests are opt-in: set `BB_REALDATA=1` plus
`BB_REALDATA_ROOT` and `BB_REALDATA_SESSIONS`. They are the 25 skips below.

**2. 81 tests that run anywhere**, on synthetic data, with an offscreen Qt:

```bash
.venv\Scripts\python -m pytest        # 81 passed, 25 skipped
```

They cover the edge cases that quietly corrupt this kind of analysis: a bout at the very start
or end of a file, a bout spanning a bin edge, all-off and all-on signals, a recording whose
length is not a multiple of the bin, non-default frame rate and bin width, and a one-frame
recording. Plus GUI tests for the grouping logic — that an override survives toggling a chip,
that "reset to auto" restores the computed group, that renaming two groups merges them, and
that a saved grouping reloads onto a copy of the data.

**3. The spec is executable.** [`spec/bb_ethos.spec.json`](spec/bb_ethos.spec.json) holds the
settings defaults, version and CLI flags as data, and `tests/test_spec.py` **fails when the code
drifts from it**. Documentation that can go stale silently is documentation that will.

**4. The screenshots are generated.** `docs/make_screenshots.py` builds example recordings,
drives the real window and captures each step, so the images above cannot drift from the app.

**5. A whole-stack check with no screen**, for build machines:
`python -m bb_ethos --smoke-test %TEMP%\bb_smoke`.

**Measured throughput:** 16 three-hour recordings, about 560 MB read over a network share,
export in roughly 75 seconds.

### Distribution: why this ships as a folder and not an .exe

Worth recording, because it is the kind of constraint that decides whether a tool gets used.

The obvious answer was PyInstaller: one `BB_ethos.exe`, hand it over, done. On the lab's managed
Windows machines, **Microsoft Defender for Endpoint — tamper-protected, not something a user can
override — refused access to the freshly built, unsigned executable.** It could not be run, or
even read.

So the app ships instead as a zip containing the **official embeddable Python, signed by the
Python Software Foundation**, the app, its libraries, and a `.bat` launcher. No new executable
is created, so there is nothing unsigned for endpoint protection to quarantine. Settings live
in `%APPDATA%` and survive an upgrade; a second launcher variant shows errors instead of
swallowing them, and a startup failure writes `startup_error.log`.

125 MB zipped, 336 MB unpacked, and it actually runs on the machines it needs to run on.

## Example data

No real recordings are committed. `docs/make_screenshots.py` generates example data in the real
format — 12 animals, 30 minutes each at 45 fps, with realistic bout structure per behaviour —
and deliberately leaves **animal 12 out of the summary file**, so the documentation always shows
the unmatched-animal case rather than a clean one that never happens.

Group names are unlabelled (`Compound A`, `Dose 0.1`). The app never interprets them, so nothing
about its behaviour depends on what they stand for.

The three real sessions used for acceptance testing stay private and are referenced only by
capture date.

## Limits and non-goals

- **No plotting and no statistics.** They plot in Prism; competing with that would be worse than
  useless. This produces paste-ready tables and stops.
- **Frame rate is an assumption.** It is not in the classifier's output, so it is a setting. Get
  it wrong and every second is wrong by that ratio — which is why it is on screen at all times
  and in every Run info sheet.
- **No minimum bout duration and no gap merging.** A bout is a raw run of above-threshold
  frames. Deliberate: smoothing rules belong to the experiment, not the exporter.
- **Distance ignores detection failures.** Frames where the animal was not detected still
  contribute, because the centroid is still populated. A still-but-mis-tracked animal therefore
  accumulates a little distance. Disclosed rather than silently filtered.
- **Windows only.** No code signing, so SmartScreen may warn on first run.
- Per-bout lengths are computed but not exported; the Summary has mean and median only.

## For developers

```
bb_ethos/core/     pure logic, no GUI imports: io, grouping, metrics, tables, export, pipeline
bb_ethos/gui/      the PySide6 window
bb_ethos/cli.py    headless entry point, same engine as the window
spec/              the machine-readable spec that tests/test_spec.py enforces
tests/             unit, GUI and opt-in real-data acceptance tests
build/             portable-folder builder (and the PyInstaller spec that lost)
```

The window and the CLI both call `core.pipeline.run_and_export`. There is one analysis
implementation and neither interface is allowed its own.

```bash
.venv\Scripts\python -m pytest                      # 81 passed, 25 skipped
.venv\Scripts\python docs\make_screenshots.py       # regenerate the images above
.venv\Scripts\python build\build_portable.py        # the distributable zip
.venv\Scripts\python -m bb_ethos --smoke-test %TEMP%\bb_smoke
```

If you change a definition, a default, a flag or an output layout, change
[`spec/bb_ethos.spec.json`](spec/bb_ethos.spec.json) in the same commit — `test_spec.py` will
fail otherwise. [`AGENTS.md`](AGENTS.md) holds the working rules for AI coding assistants;
[`SPEC.md`](SPEC.md) and [`SPEC_distance.md`](SPEC_distance.md) are the design history and are
partly superseded — the JSON spec and the tests are authoritative.
