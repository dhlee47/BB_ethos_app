"""Analysis settings shared by the GUI, the CLI and the tests."""

from dataclasses import dataclass, field

# Behaviors analysed by default. Any other prob_<name> column found in the
# ethos output (rear, not_moving, others, ...) can be switched on in Settings.
DEFAULT_BEHAVIORS = ["locomotion", "groom", "lick", "scratch"]


def default_behaviors(available: list) -> list:
    """What the app analyzes unless the user chooses otherwise: every behavior in the
    ethos file except "others" (the catch-all class)."""
    chosen = [b for b in available if b != "others"]
    return chosen or list(available)[:1]


@dataclass
class Settings:
    fps: float = 45.0                    # frames per second (not stored in the CSV)
    default_threshold: float = 0.95      # frame is "on" if probability > threshold
    thresholds: dict = field(default_factory=dict)  # per-behavior overrides
    bin_minutes: float = 5.0             # width of the binned tables
    step_seconds: float = 1.0            # sampling step of the cumulative tables
    behaviors: list = field(default_factory=lambda: list(DEFAULT_BEHAVIORS))
    behaviors_customized: bool = False   # False = follow default_behaviors() for each folder
    export_csv: bool = False             # also write every sheet as a CSV
    alphabetical_groups: bool = True     # order groups A-Z (False = order of first appearance)
    distance_enabled: bool = True        # add distance traveled where a features.h5 exists
    pixels_per_mm: float = 9.3           # calibration for the distance unit
    distance_unit: str = "cm"            # "cm" or "px"

    def threshold_for(self, behavior: str) -> float:
        return float(self.thresholds.get(behavior, self.default_threshold))

    @property
    def frames_per_bin(self) -> int:
        return max(1, int(round(self.bin_minutes * 60.0 * self.fps)))

    @property
    def distance_label(self) -> str:
        return "px" if self.distance_unit == "px" else "cm"

    def px_to_unit(self, pixels):
        """Convert pixels to the output unit (cm = px / (pixels_per_mm * 10))."""
        if self.distance_unit == "px":
            return pixels
        return pixels / (self.pixels_per_mm * 10.0)

    def validate(self) -> list:
        """Return a list of plain-language problems (empty list = fine)."""
        problems = []
        if not self.fps > 0:
            problems.append("Frame rate must be greater than 0.")
        if not self.bin_minutes > 0:
            problems.append("Bin width must be greater than 0 minutes.")
        if not self.step_seconds > 0:
            problems.append("Cumulative step must be greater than 0 seconds.")
        if not self.behaviors:
            problems.append("Pick at least one behavior to analyze.")
        if self.distance_unit not in ("cm", "px"):
            problems.append("Distance unit must be cm or px.")
        if self.distance_enabled and not self.pixels_per_mm > 0:
            problems.append("Pixels per mm must be greater than 0.")
        for name in ["(default)"] + list(self.behaviors):
            t = self.default_threshold if name == "(default)" else self.threshold_for(name)
            if not 0.0 <= t <= 1.0:
                problems.append(f"Threshold for {name} must be between 0 and 1.")
        return problems

    def to_dict(self) -> dict:
        return {
            "fps": self.fps,
            "default_threshold": self.default_threshold,
            "thresholds": dict(self.thresholds),
            "bin_minutes": self.bin_minutes,
            "step_seconds": self.step_seconds,
            "behaviors": list(self.behaviors),
            "behaviors_customized": self.behaviors_customized,
            "export_csv": self.export_csv,
            "alphabetical_groups": self.alphabetical_groups,
            "distance_enabled": self.distance_enabled,
            "pixels_per_mm": self.pixels_per_mm,
            "distance_unit": self.distance_unit,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        base = cls()
        for key, value in (data or {}).items():
            if hasattr(base, key):
                setattr(base, key, value)
        return base
