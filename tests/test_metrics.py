import numpy as np
import pytest

from bb_ethos.core import metrics
from bb_ethos.core.settings import Settings

FPS = 45
BIN = 13500  # frames in a 5 minute bin at 45 fps


def prob_from_runs(n, spans, low=0.1, high=0.99):
    p = np.full(n, low, dtype=np.float32)
    for start, length in spans:
        p[start:start + length] = high
    return p


def test_bout_starts_and_lengths_basic():
    on = np.array([0, 1, 1, 1, 0, 0, 1, 0], dtype=bool)
    starts, lengths = metrics.bout_starts_and_lengths(on)
    assert starts.tolist() == [1, 6]
    assert lengths.tolist() == [3, 1]


def test_bouts_at_file_start_and_end():
    on = np.array([1, 1, 0, 0, 1, 1], dtype=bool)
    starts, lengths = metrics.bout_starts_and_lengths(on)
    assert starts.tolist() == [0, 4]
    assert lengths.tolist() == [2, 2]


def test_all_off_and_all_on():
    s = Settings()
    off = metrics.compute_behavior("scratch", np.full(1000, 0.1, np.float32), s)
    assert off.total_bouts == 0 and off.total_seconds == 0
    assert np.isnan(off.mean_bout_seconds)
    on = metrics.compute_behavior("scratch", np.full(1000, 0.99, np.float32), s)
    assert on.total_bouts == 1
    assert on.total_seconds == pytest.approx(1000 / FPS)
    assert on.percent_time == pytest.approx(100.0)


def test_threshold_is_strictly_greater():
    p = np.full(100, 0.95, np.float32)
    r = metrics.compute_behavior("scratch", p, Settings(default_threshold=0.95))
    assert r.total_bouts == 0
    r = metrics.compute_behavior("scratch", p, Settings(default_threshold=0.94))
    assert r.total_bouts == 1


def test_totals_and_bout_stats():
    p = prob_from_runs(2000, [(100, 45), (500, 90)])
    r = metrics.compute_behavior("scratch", p, Settings())
    assert r.total_bouts == 2
    assert r.total_seconds == pytest.approx(135 / FPS)
    assert r.mean_bout_seconds == pytest.approx(1.5)
    assert r.median_bout_seconds == pytest.approx(1.5)


def test_bout_spanning_bin_edge_counted_once_in_start_bin():
    # starts 100 frames before the edge, runs 300 frames: 100 frames in bin 0, 200 in bin 1
    p = prob_from_runs(BIN * 2, [(BIN - 100, 300)])
    r = metrics.compute_behavior("scratch", p, Settings())
    assert r.binned_bouts.tolist() == [1, 0]
    assert r.binned_seconds.tolist() == pytest.approx([100 / FPS, 200 / FPS])


def test_partial_final_bin_is_kept():
    n = BIN * 2 + 1000
    p = prob_from_runs(n, [(BIN * 2 + 10, 50)])
    result = metrics.analyze_probabilities({"scratch": p}, Settings())
    r = result.behaviors["scratch"]
    assert len(r.binned_seconds) == 3
    assert r.binned_seconds[2] == pytest.approx(50 / FPS)
    assert result.last_bin_seconds == pytest.approx(1000 / FPS)


def test_cumulative_definition_and_consistency():
    p = prob_from_runs(BIN * 2, [(10, 100), (BIN + 5, 40)])
    r = metrics.compute_behavior("scratch", p, Settings(step_seconds=1.0))
    assert r.cumulative_seconds[0] == 0 and r.cumulative_bouts[0] == 0
    assert r.cumulative_seconds[-1] == pytest.approx(r.total_seconds)
    assert r.cumulative_bouts[-1] == r.total_bouts
    assert np.all(np.diff(r.cumulative_seconds) >= 0)
    # at t = 300 s the cumulative equals the first bin
    assert r.cumulative_seconds[300] == pytest.approx(r.binned_seconds[0])
    assert r.cumulative_bouts[300] == r.binned_bouts[0]
    # value at t covers the FIRST t seconds: a bout starting at frame 50 (just after 1 s = 45 frames)
    # is not in the first second, but is in the first two seconds
    p2 = prob_from_runs(450, [(50, 10)])
    r2 = metrics.compute_behavior("scratch", p2, Settings())
    assert r2.cumulative_bouts[1] == 0 and r2.cumulative_seconds[1] == 0
    assert r2.cumulative_bouts[2] == 1 and r2.cumulative_seconds[2] == pytest.approx(10 / FPS)


def test_cumulative_final_value_equals_total_when_not_multiple_of_step():
    n = 477285  # 10606.33 s, the odd-length 3 h recordings
    p = prob_from_runs(n, [(n - 20, 20)])
    r = metrics.compute_behavior("scratch", p, Settings())
    assert len(r.cumulative_seconds) == 10608      # t = 0 .. 10607 s
    assert r.cumulative_seconds[-1] == pytest.approx(r.total_seconds)
    assert r.cumulative_bouts[-1] == 1


def test_non_default_fps_bin_and_step():
    s = Settings(fps=30, bin_minutes=1, step_seconds=5)
    n = 30 * 60 * 3  # 3 minutes
    p = prob_from_runs(n, [(0, 30), (30 * 60 + 10, 60)])
    r = metrics.compute_behavior("scratch", p, s)
    assert len(r.binned_seconds) == 3
    assert r.binned_seconds.tolist() == pytest.approx([1.0, 2.0, 0.0])
    assert r.binned_bouts.tolist() == [1, 1, 0]
    assert len(r.cumulative_seconds) == 180 // 5 + 1
    assert r.cumulative_seconds[-1] == pytest.approx(3.0)


def test_per_behavior_threshold():
    p = np.full(100, 0.92, np.float32)
    s = Settings(default_threshold=0.95, thresholds={"scratch": 0.9})
    assert metrics.compute_behavior("scratch", p, s).total_bouts == 1
    assert metrics.compute_behavior("groom", p, s).total_bouts == 0


def test_settings_validation():
    assert Settings().validate() == []
    assert Settings(fps=0).validate()
    assert Settings(default_threshold=1.5).validate()
    assert Settings(behaviors=[]).validate()
