# BB ethos

BB ethos turns **ethos behavior-probability output** into Excel tables of **cumulative, binned and
total seconds and bouts** for every behavior in the file except "others" (not moving, locomotion,
rear, groom, lick, scratch; tick or untick behaviors under *Settings*), ready to paste into
GraphPad Prism. No command line, no code, no editing per experiment.

> The screenshots below are generated from example recordings (12 animals, 30 minutes each).
> Group names are left unlabelled on purpose (*Compound A*, *Dose 0.1*) rather than naming what
> was dosed: the app treats them as plain text either way.

**On this page:** [Quick start](#quick-start) · [Step by step](#step-by-step) ·
[What you get](#what-you-get) · [If something looks off](#if-something-looks-off) ·
[Tips](#tips) · [For developers and LLM collaborators](#for-developers-and-llm-collaborators)

---

## Quick start

1. Unzip `BB_ethos_v<version>.zip` to your own disk, double-click **Start BB ethos.bat**.
2. **Choose folder...** (the one that holds your animal folders).
3. Tick the **Group by** chips that define your groups. Fix any red rows.
4. Click **Run**, then open the three Excel files and copy columns into Prism.

---

## Step by step

### 1. Install (once)

1. Copy `BB_ethos_v<version>.zip` to your own computer (Documents or the Desktop is fine). Don't run
   it from the network drive: it starts faster from your own disk.
2. Right-click the zip, choose **Extract All**.
3. Open the new folder and double-click **Start BB ethos.bat**.
   - The first start can take a few seconds while Windows checks the files.
   - If nothing opens, double-click **Start BB ethos (shows errors).bat** instead and send the
     message you see to whoever maintains the app.

To update, unzip the new version next to the old one. Your settings are kept.

### 2. Choose your data folder

![The empty start window](docs/img/01_start.png)

Click **Choose folder...** and pick the folder that holds your animal folders. Each animal folder
has an `ethos` folder inside it. You can also **drag the folder onto the window**. Data can be on
your computer or on the network share.

BB ethos looks up to four folders down for files called `infer_labels_probs.csv`; each one is one
recording. If you see *No ethos output was found*, you picked a folder that is too deep or too
shallow: pick the one that contains the animal folders.

### 3. Check the table and the groups

![The window after loading a folder](docs/img/02_loaded.png)

After loading you see one row per recording:

| Column | What it is |
|---|---|
| **Use** | Untick to leave an animal out of this run (it is not deleted). |
| **Animal**, **Capture** | The animal id and when it was recorded, read from the folder name. |
| *(variable columns)* | The treatment information from the `ethos_summary_*.csv` file, if your folder has one (here *Compound* and *Dose*). |
| **Group** | The group this animal will be in, in the output tables. |
| **Length** | Recording length. |
| **Status** | *Ready*, or what is wrong (see [If something looks off](#if-something-looks-off)). |

**Choosing what defines a group.** If the folder has an `ethos_summary_*.csv`, its variables appear
as **chips** under **Group by** (purple = ticked). Tick the ones that define your groups. Ticking
two gives their combinations, for example *Compound B + Dose 0.1*. The **Groups** strip at the
bottom lists every group and how many animals are in it, and updates as you tick.

**No summary file?** The chips are only *Capture date*, *Capture time* and *Animal id*. Type the
groups yourself (below). To give every animal its own group, tick *Animal id* (and *Capture time*
too if the same ids are reused in different sessions).

**Red row, "Needs a group".** In the picture, animal 12 is not in the summary file, so the app
can't know its group. It is never dropped silently. Type a group for it (next step), or untick
**Use**. **Run** stays blocked until every ticked row has a group.

### 4. Change a group by hand (optional)

![A group typed by hand shows in plum](docs/img/03_manual_group.png)

- **One animal:** click its **Group** cell and type. The cell turns plum (set by hand) and keeps your
  value even if you later change the ticked chips. In the picture, animal 12 was given the same
  name as its neighbors, so it joined that group (the strip now shows *Compound B + Dose 1* with 4).
  Clear the cell, or press **Delete**, to go back to automatic.
- **Several animals:** select rows, right-click, **Set group for selected rows...**
- **From Excel:** copy a column of group names in Excel, select the first **Group** cell, paste.
- **Rename a group** for all its members: click its name in the **Groups** strip. Giving two groups
  the same name **merges** them.
- **Order of the groups** in the output: alphabetical by default (so each group is one block). To put
  the control first, right-click a group in the strip and choose **Move earlier in the output**.
- **Start over:** **Edit > Reset all groups to automatic**.

**Keep your grouping for later.** **File > Save grouping...** writes a small CSV. **File > Load
grouping...** brings it back. It matches on capture date, time and animal id, so it also works on a
copy of the data.

### 5. Check the settings (usually leave them alone)

![The Settings window](docs/img/04_settings.png)

The line above the **Run** button summarizes the settings (here: *45 fps, threshold 0.95, 5 min
bins, 1 s steps*). Click **Edit...** to change them.

- **Behaviors to analyze:** tick the ones you want (everything except *Others* by default).
- **Save results to:** leave empty to save next to your data.
- **Also save every sheet as a CSV file.**
- **Order groups alphabetically in the output.**
- **Distance traveled:** on when the animal folders have a `features.h5` beside the `ethos` folder
  (greyed out if none is found).
- **Advanced** (click to open): frame rate (default 45 fps; it isn't stored in the ethos files),
  threshold (default 0.95; a frame counts as the behavior when its probability is **above** it),
  bin width (default 5 minutes), step of the cumulative tables (default 1 second), and for
  distance the calibration (default 9.3 pixels per mm) and unit (cm or px).

### 6. Run

![After a run](docs/img/05_done.png)

Click **Run**. A progress bar shows each animal as it is read, and you can **Cancel** (nothing is
written if you do). When it says *Done. Wrote 3 workbooks to ...*, click **Open output folder**.

### 7. Use the results in Prism

![Layout of the Binned file](docs/img/06_binned_sheet.png)

*The top-left of one sheet in the Binned file.*

Open the Excel files. Each data sheet has the **group name in the first row**, repeated for every
animal in that group, and the columns are ordered group by group. Select a block, copy, and paste
into a Prism *grouped* table: each group becomes a set of replicate subcolumns.

![Layout of the Summary file](docs/img/07_summary_sheet.png)

*The Summary file: one row per animal.*

---

## What you get

Three Excel files, named `<folder>_<type>_<date-time>.xlsx`:

| File | Sheets | Rows |
|---|---|---|
| `..._Cumulative_...xlsx` | one per behavior, in seconds and in bouts | time in seconds (every 1 s by default) |
| `..._Binned_...xlsx` | one per behavior, in seconds and in bouts | one row per 5 minute bin (adjustable) |
| `..._Summary_...xlsx` | one row per animal: total seconds, total bouts, mean and median bout length, percent of recording time | |

**Distance traveled (optional).** If an animal folder has a `features.h5` beside its `ethos`
folder, the Cumulative and Binned files get a `Distance (cm)` sheet and the Summary gets total
distance and mean speed. Switch it on or off under *Settings*. Animals without a `features.h5`
stay blank. Every frame is used, including those where the animal was not detected.

Every file also has a **Run info** sheet listing the settings, groups, manual overrides and source
files, so a result can always be traced back.

**How the numbers are defined**

- Units are **seconds**, **minutes** and **bouts**. There are no frame counts.
- A **bout** is a run of consecutive frames above the threshold. It is counted at the time it starts,
  so a bout that crosses a bin edge is counted once, in the bin where it began.
- *Cumulative* at time t means the first t seconds of the recording. Its last value equals the
  animal's total in the Summary, and the binned values add up to the same total.
- Recordings of different lengths are fine. A shorter recording is **blank** (not zero) after it
  ends. A final partial bin counts only the data that exists.

---

## If something looks off

| You see | Meaning |
|---|---|
| **Needs a group** (red) | A ticked animal has no group. Type one, or untick *Use*. |
| **no summary row** | That recording couldn't be matched to the summary file. Type its group. |
| *No ethos output was found* | Choose the folder that contains the animal folders (it looks 4 levels down). |
| A recording is skipped | Its file is missing a column or can't be read. The reason is listed in the message and in the Run info sheet. |
| *Run* shows a message instead of running | It says what is missing: usually a recording without a group, or nothing ticked in *Use*. |
| Distance is blank for an animal | No usable `features.h5` beside its `ethos` folder. The behavior sheets are unaffected. |

## Tips

- Windows dark mode can make some table colors hard to read. If so, switch Windows to light mode
  while you use the app.
- Frame rate matters: if your recordings are not 45 fps, set it under *Settings > Advanced*, or all
  the seconds will be off by that ratio.
- Starting from a copy of the data works fine; use *Save grouping* / *Load grouping* to repeat a grouping.

---

## For developers and LLM collaborators

**Machine-readable spec:** [`spec/bb_ethos.spec.json`](spec/bb_ethos.spec.json) describes the
inputs, grouping rules, metric definitions, settings and defaults, output layout, CLI, invariants
and non-goals in one JSON file. Point your own AI assistant at it, plus [`AGENTS.md`](AGENTS.md)
(working rules for coding assistants). `tests/test_spec.py` fails if the spec's defaults, version
or CLI flags drift from the code. The narrative design notes are in [`SPEC.md`](SPEC.md) and
[`SPEC_distance.md`](SPEC_distance.md).

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest                        # fast tests, no network needed
set BB_REALDATA=1 && .venv\Scripts\python -m pytest tests\test_realdata.py   # needs the lab share
.venv\Scripts\python run_app.py                       # the window
.venv\Scripts\python -m bb_ethos cli run <folder> --out <dir>   # headless, same engine
.venv\Scripts\python build\build_portable.py          # dist\portable\BB_ethos_v<version>.zip (recommended)
.venv\Scripts\python -m bb_ethos --smoke-test %TEMP%\bb_smoke   # checks the whole stack with no screen
.venv\Scripts\python docs\make_screenshots.py         # regenerates the images above (synthetic data)
build\build.bat                                       # alternative: a PyInstaller .exe (see below)
```

**Distribution.** `build_portable.py` builds a folder containing the official, signed embeddable
Python plus the app and its libraries, with a double-click launcher (`Start BB ethos.bat`). No
new executable is created, which matters where endpoint protection blocks unknown, unsigned
programs: on the lab's managed machines Defender for Endpoint refused access to the PyInstaller
`BB_ethos.exe` (`build\build.bat`), while the portable folder ran normally. The embeddable
Python must match the interpreter running the build script (3.14); it is downloaded from
python.org once and cached in `build\cache`. Update by building a new zip; settings live in
`%APPDATA%\BB_ethos` and carry over.

Layout: `bb_ethos/core` is pure logic with no GUI (`io`, `grouping`, `metrics`, `tables`,
`export`, `pipeline`); `bb_ethos/gui` is the PySide6 window; `tests/` holds unit, GUI and
real-data acceptance tests.
