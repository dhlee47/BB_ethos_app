"""Per-recording metrics. Pure numpy, no I/O, no GUI.

Definitions (see SPEC.md, section 5):
  * A frame is "on" for a behavior if its probability is strictly greater
    than the threshold.
  * A bout is a maximal run of consecutive "on" frames. Bouts are attributed
    to the time of their FIRST frame.
  * Seconds = frames / fps.
  * Cumulative: computed at full frame resolution, then sampled every
    `step_seconds`. The value at time t covers the first t seconds of the
    recording (the t = 0 row is 0). The last row is at ceil(duration/step)
    steps, so the final cumulative value always equals the recording total.
  * Binned: non-overlapping windows of `bin_minutes`. A trailing partial bin
    is kept and counts only the data that exists.
"""

from dataclasses import dataclass, field

import numpy as np

from .settings import Settings


def bout_starts_and_lengths(on: np.ndarray):
    """Return (start_frame, length_in_frames) arrays for every run of True."""
    padded = np.concatenate(([0], on.astype(np.int8, copy=False), [0]))
    delta = np.diff(padded)
    starts = np.flatnonzero(delta == 1)
    ends = np.flatnonzero(delta == -1)
    return starts, ends - starts


@dataclass
class BehaviorResult:
    behavior: str
    threshold: float
    cumulative_seconds: np.ndarray
    cumulative_bouts: np.ndarray
    binned_seconds: np.ndarray
    binned_bouts: np.ndarray
    total_seconds: float
    total_bouts: int
    mean_bout_seconds: float
    median_bout_seconds: float
    percent_time: float
    bout_seconds: np.ndarray = field(repr=False, default_factory=lambda: np.array([]))


@dataclass
class DistanceResult:
    """Distance traveled from the centroid, in the output unit (settings.distance_unit)."""
    n_frames: int
    cumulative: np.ndarray
    binned: np.ndarray
    total: float
    mean_speed: float                  # unit per second
    fps_in_file: float | None = None


@dataclass
class RecordingResult:
    n_frames: int
    fps: float
    duration_seconds: float
    step_seconds: float
    bin_minutes: float
    last_bin_seconds: float            # true length of the final (maybe partial) bin
    behaviors: dict = field(default_factory=dict)
    distance: DistanceResult | None = None
    distance_note: str = ""            # why distance is missing, or a mismatch warning

    @property
    def duration_minutes(self) -> float:
        return self.duration_seconds / 60.0

    @property
    def n_bins(self) -> int:
        any_result = next(iter(self.behaviors.values()), None)
        return 0 if any_result is None else len(any_result.binned_seconds)


def compute_behavior(behavior: str, prob: np.ndarray, settings: Settings) -> BehaviorResult:
    fps = float(settings.fps)
    threshold = settings.threshold_for(behavior)
    n_frames = len(prob)
    duration = n_frames / fps

    on = prob > threshold                      # NaN compares False
    starts, lengths = bout_starts_and_lengths(on)

    # --- cumulative, sampled after cumulating at full resolution ---
    n_steps = int(np.ceil(duration / settings.step_seconds - 1e-9)) if n_frames else 0
    times = np.arange(n_steps + 1) * settings.step_seconds
    frame_idx = np.minimum(np.rint(times * fps).astype(np.int64), n_frames)
    cum_frames = np.concatenate(([0], np.cumsum(on, dtype=np.int64)))
    cumulative_seconds = cum_frames[frame_idx] / fps
    cumulative_bouts = np.searchsorted(starts, frame_idx, side="left").astype(np.int64)

    # --- binned ---
    fpb = settings.frames_per_bin
    n_bins = int(np.ceil(n_frames / fpb)) if n_frames else 0
    on_idx = np.flatnonzero(on)
    binned_seconds = np.bincount(on_idx // fpb, minlength=n_bins)[:n_bins] / fps
    binned_bouts = np.bincount(starts // fpb, minlength=n_bins)[:n_bins].astype(np.int64)

    bout_seconds = lengths / fps
    total_seconds = float(on.sum()) / fps
    has_bouts = len(bout_seconds) > 0
    return BehaviorResult(
        behavior=behavior,
        threshold=threshold,
        cumulative_seconds=cumulative_seconds,
        cumulative_bouts=cumulative_bouts,
        binned_seconds=binned_seconds,
        binned_bouts=binned_bouts,
        total_seconds=total_seconds,
        total_bouts=int(len(starts)),
        mean_bout_seconds=float(bout_seconds.mean()) if has_bouts else float("nan"),
        median_bout_seconds=float(np.median(bout_seconds)) if has_bouts else float("nan"),
        percent_time=(100.0 * total_seconds / duration) if duration > 0 else float("nan"),
        bout_seconds=bout_seconds,
    )


def analyze_probabilities(probs: dict, settings: Settings) -> RecordingResult:
    """probs: {behavior: float array of per-frame probabilities}."""
    n_frames = len(next(iter(probs.values())))
    fps = float(settings.fps)
    fpb = settings.frames_per_bin
    n_bins = int(np.ceil(n_frames / fpb)) if n_frames else 0
    last_bin_frames = n_frames - (n_bins - 1) * fpb if n_bins else 0
    result = RecordingResult(
        n_frames=n_frames,
        fps=fps,
        duration_seconds=n_frames / fps,
        step_seconds=settings.step_seconds,
        bin_minutes=settings.bin_minutes,
        last_bin_seconds=last_bin_frames / fps,
    )
    for behavior, prob in probs.items():
        result.behaviors[behavior] = compute_behavior(behavior, prob, settings)
    return result


def compute_distance(x: np.ndarray, y: np.ndarray, settings: Settings,
                     fps_in_file: float | None = None) -> DistanceResult:
    """Distance traveled from centroid positions (SPEC_distance.md, section 5).

    Step i (frame i-1 -> i) is attributed to frame i. The cumulative value at frame index k covers
    the steps attributed to frames < k, so the last value, the total and the sum of the bins agree.
    """
    fps = float(settings.fps)
    n_frames = len(x)
    steps_px = np.zeros(n_frames, dtype=np.float64)
    if n_frames > 1:
        steps_px[1:] = np.hypot(np.diff(x), np.diff(y))
    steps = settings.px_to_unit(steps_px)
    duration = n_frames / fps

    n_steps = int(np.ceil(duration / settings.step_seconds - 1e-9)) if n_frames else 0
    times = np.arange(n_steps + 1) * settings.step_seconds
    frame_idx = np.minimum(np.rint(times * fps).astype(np.int64), n_frames)
    cum = np.concatenate(([0.0], np.cumsum(steps)))
    cumulative = cum[frame_idx]

    fpb = settings.frames_per_bin
    n_bins = int(np.ceil(n_frames / fpb)) if n_frames else 0
    binned = np.bincount(np.arange(n_frames) // fpb, weights=steps, minlength=n_bins)[:n_bins]

    total = float(steps.sum())
    return DistanceResult(
        n_frames=n_frames, cumulative=cumulative, binned=binned, total=total,
        mean_speed=(total / duration) if duration > 0 else float("nan"), fps_in_file=fps_in_file)
