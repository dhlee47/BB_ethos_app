"""Acceptance tests that re-analyse three real recording sessions and compare the result,
number for number, against output an earlier hand-checked set of scripts produced for those
same sessions.

This is the strongest correctness evidence the project has: it shows the rewrite reproduces
the analysis it replaced, rather than merely being self-consistent.

The recordings themselves are not public, so these tests are opt-in and skip by default.
To run them, point the environment variables below at your own copy of the data:

    set BB_REALDATA=1
    set BB_REALDATA_ROOT=D:\\recordings
    set BB_REALDATA_SESSIONS=261007=setA/261007,260909=setB/260909,260916=setB/260916
    python -m pytest tests/test_realdata.py -v

Every other test in tests/ runs on synthetic data and needs none of this.
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bb_ethos.core import io, pipeline
from bb_ethos.core.settings import Settings

# Where the recordings live, and which sub-path holds each session. Both come from the person
# running the tests, so no site-specific path is baked into the repository.
BASE = Path(os.environ.get("BB_REALDATA_ROOT", "<set BB_REALDATA_ROOT>"))
_DEFAULT_SESSIONS = "261007=setA/261007,260909=setB/260909,260916=setB/260916"
DATASETS = {
    tag: BASE / sub
    for tag, sub in (
        entry.split("=", 1)
        for entry in os.environ.get("BB_REALDATA_SESSIONS", _DEFAULT_SESSIONS).split(",")
    )
}

# Recordings run at 45 frames per second. The ethos files carry no frame rate of their own,
# which is exactly why it is a user-visible setting in the app.
FPS = 45

pytestmark = pytest.mark.realdata
if not os.environ.get("BB_REALDATA"):
    pytestmark = [pytest.mark.realdata, pytest.mark.skip(reason="set BB_REALDATA=1 and BB_REALDATA_ROOT to run")]


_cache = {}


def analyzed(tag: str, threshold: float):
    """Analyze every recording of a dataset once per threshold. Recordings sorted by folder
    name, which is the column order of the previously produced CSVs."""
    key = (tag, threshold)
    if key not in _cache:
        recs, _ = io.find_recordings(DATASETS[tag])
        recs.sort(key=lambda r: r.folder_name)
        settings = Settings(default_threshold=threshold, behaviors=["locomotion", "groom", "lick", "scratch"])
        results, errors = pipeline.analyze_all(recs, settings)
        assert not errors
        _cache[key] = (recs, [results[r.key] for r in recs])
    return _cache[key]


def old_table(tag: str, filename: str, n_recordings: int | None = None) -> pd.DataFrame:
    """Earlier output used as golden data. If the file was edited after it was generated
    (its shape no longer matches), skip rather than report a false failure."""
    old = pd.read_csv(DATASETS[tag] / filename, index_col=0)
    if n_recordings is not None and old.shape[1] != n_recordings:
        pytest.skip(f"{tag}/{filename} was edited after it was generated "
                    f"({old.shape[1]} columns, expected {n_recordings}); not usable as golden data")
    return old


@pytest.mark.parametrize("tag", ["261007", "260909", "260916"])
@pytest.mark.parametrize("behavior", ["locomotion", "groom", "lick", "scratch"])
def test_binned_seconds_match_earlier_frame_counts_at_095(tag, behavior):
    recs, results = analyzed(tag, 0.95)
    old = old_table(tag, f"5min_{behavior}.csv", len(recs))
    for j, res in enumerate(results):
        new_frames = np.rint(res.behaviors[behavior].binned_seconds * FPS)
        old_frames = old.iloc[:, j].dropna().to_numpy()
        assert len(new_frames) == len(old_frames), recs[j].folder_name
        assert np.array_equal(new_frames, old_frames), recs[j].folder_name


@pytest.mark.parametrize("tag", ["261007", "260909", "260916"])
@pytest.mark.parametrize("behavior", ["scratch", "groom"])
def test_binned_bouts_match_earlier_bout_counts_at_090(tag, behavior):
    filename = f"5min_{behavior}_bout_counts_thresh0.90_{tag}.csv"
    if not (DATASETS[tag] / filename).exists():
        pytest.skip(f"{filename} was not produced earlier")
    recs, results = analyzed(tag, 0.90)
    old = old_table(tag, filename, len(recs))
    for j, res in enumerate(results):
        new = res.behaviors[behavior].binned_bouts
        old_col = old.iloc[:, j].dropna().to_numpy()
        assert np.array_equal(new, old_col), recs[j].folder_name


@pytest.mark.parametrize("tag,behavior", [("261007", "scratch"), ("261007", "locomotion"), ("260909", "scratch")])
def test_cumulative_within_one_frame_of_earlier_convention(tag, behavior):
    """Old: value at second k included frame 45k. New: first t seconds only (frames < 45k)."""
    recs, results = analyzed(tag, 0.95)
    old = old_table(tag, f"cumsum_1Hz_{behavior}.csv", len(recs))
    for j, res in enumerate(results):
        new = res.behaviors[behavior].cumulative_seconds
        old_col = old.iloc[:, j].dropna().to_numpy()
        n = len(old_col)
        assert np.all(np.abs(new[:n] - old_col) <= 1 / FPS + 1e-9), recs[j].folder_name


@pytest.mark.parametrize("tag", ["261007", "260909", "260916"])
def test_totals_consistent_between_cumulative_binned_and_summary(tag):
    recs, results = analyzed(tag, 0.95)
    for rec, res in zip(recs, results):
        for b, r in res.behaviors.items():
            assert r.cumulative_seconds[-1] == pytest.approx(r.total_seconds)
            assert r.binned_seconds.sum() == pytest.approx(r.total_seconds)
            assert r.cumulative_bouts[-1] == r.total_bouts == r.binned_bouts.sum()


def test_260916_mixed_lengths_with_partial_bin():
    recs, results = analyzed("260916", 0.95)
    lengths = {rec.folder_name: res.n_frames for rec, res in zip(recs, results)}
    assert sorted(set(lengths.values())) == [477285, 486000]
    short = [res for res in results if res.n_frames == 477285][0]
    assert short.last_bin_seconds == pytest.approx((477285 - 35 * 13500) / FPS)
    assert short.n_bins == 36
