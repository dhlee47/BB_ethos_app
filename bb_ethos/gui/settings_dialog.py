"""The Settings dialog behind the [Edit] button (SPEC section 7, item 5).

Everyday choices are visible (behaviors, where results go, extras). The analysis parameters
(frame rate, threshold, bin width, step, per-behavior thresholds) sit under "Advanced",
collapsed by default.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QToolButton, QVBoxLayout, QWidget)

from ..core.settings import Settings, default_behaviors
from ..core.tables import behavior_label


def _spin(value, low, high, step, decimals):
    box = QDoubleSpinBox()
    box.setRange(low, high)
    box.setSingleStep(step)
    box.setDecimals(decimals)
    box.setValue(value)
    box.setMinimumWidth(110)
    return box


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, available_behaviors: list, output_folder: str,
                 data_folder: str = "", parent=None, distance_available: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(480)
        self._available = list(available_behaviors) or list(settings.behaviors)

        # ---- behaviors
        behaviors_box = QGroupBox("Behaviors to analyze")
        behaviors_layout = QHBoxLayout(behaviors_box)
        self.behavior_checks = {}
        for b in self._available:
            check = QCheckBox(behavior_label(b))
            check.setChecked(b in settings.behaviors)
            self.behavior_checks[b] = check
            behaviors_layout.addWidget(check)
        behaviors_layout.addStretch(1)

        # ---- where results go
        out_row = QWidget()
        out_layout = QHBoxLayout(out_row)
        out_layout.setContentsMargins(0, 0, 0, 0)
        self.output = QLineEdit(output_folder)
        self.output.setPlaceholderText(data_folder or "The data folder (where your animal folders are)")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        out_layout.addWidget(self.output, 1)
        out_layout.addWidget(browse)
        out_hint = QLabel("Leave empty to save in the data folder.")
        out_hint.setObjectName("hint")

        self.export_csv = QCheckBox("Also save every sheet as a CSV file")
        self.export_csv.setChecked(settings.export_csv)
        self.alphabetical = QCheckBox("Order groups alphabetically in the output")
        self.alphabetical.setChecked(settings.alphabetical_groups)
        self.distance = QCheckBox("Distance traveled (from features.h5)")
        self.distance.setChecked(settings.distance_enabled and distance_available)
        self.distance.setEnabled(distance_available)
        distance_hint = QLabel("Needs a features.h5 beside each ethos folder; animals without one are left blank."
                               if distance_available else
                               "No features.h5 found beside the ethos folders in this folder.")
        distance_hint.setObjectName("hint")
        self._distance_saved = settings.distance_enabled

        # ---- advanced (collapsed)
        self.advanced_toggle = QToolButton()
        self.advanced_toggle.setObjectName("linkButton")
        self.advanced_toggle.setText("Advanced")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.advanced_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_toggle.toggled.connect(self._toggle_advanced)

        self.advanced = QWidget()
        adv = QVBoxLayout(self.advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.fps = _spin(settings.fps, 1, 1000, 1, 2)
        self.threshold = _spin(settings.default_threshold, 0, 1, 0.01, 3)
        self.bin_minutes = _spin(settings.bin_minutes, 0.1, 1440, 1, 2)
        self.step_seconds = _spin(settings.step_seconds, 0.1, 3600, 1, 2)
        form.addRow("Frame rate (frames per second)", self.fps)
        form.addRow("Threshold (probability above)", self.threshold)
        form.addRow("Bin width (minutes)", self.bin_minutes)
        form.addRow("Cumulative step (seconds)", self.step_seconds)
        self.pixels_per_mm = _spin(settings.pixels_per_mm, 0.001, 10000, 0.1, 3)
        self.distance_unit = QComboBox()
        self.distance_unit.addItems(["cm", "px"])
        self.distance_unit.setCurrentText(settings.distance_unit if settings.distance_unit in ("cm", "px") else "cm")
        form.addRow("Distance: pixels per mm", self.pixels_per_mm)
        form.addRow("Distance: output unit", self.distance_unit)
        adv.addLayout(form)

        self.per_behavior_box = QGroupBox("Different threshold for some behaviors")
        self.per_behavior_box.setCheckable(True)
        self.per_behavior_box.setChecked(bool(settings.thresholds))
        per_form = QFormLayout(self.per_behavior_box)
        self.behavior_thresholds = {}
        for b in self._available:
            spin = _spin(settings.threshold_for(b), 0, 1, 0.01, 3)
            self.behavior_thresholds[b] = spin
            per_form.addRow(behavior_label(b), spin)
        adv.addWidget(self.per_behavior_box)
        self.advanced.setVisible(False)

        # per-behavior boxes that still equal the default follow it when the default changes
        self._last_default = settings.default_threshold
        self.threshold.valueChanged.connect(self._default_changed)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        reset = buttons.addButton("Reset to defaults", QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(self._reset)

        layout = QVBoxLayout(self)
        layout.addWidget(behaviors_box)
        layout.addWidget(QLabel("Save results to"))
        layout.addWidget(out_row)
        layout.addWidget(out_hint)
        layout.addWidget(self.export_csv)
        layout.addWidget(self.alphabetical)
        layout.addWidget(self.distance)
        layout.addWidget(distance_hint)
        layout.addWidget(self.advanced_toggle)
        layout.addWidget(self.advanced)
        layout.addStretch(1)
        layout.addWidget(buttons)

    # ---------------------------------------------------------------- slots
    def _toggle_advanced(self, on: bool):
        self.advanced.setVisible(on)
        self.advanced_toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.adjustSize()

    def _default_changed(self, new_value: float):
        for spin in self.behavior_thresholds.values():
            if abs(spin.value() - self._last_default) < 1e-9:
                spin.setValue(new_value)
        self._last_default = new_value

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Choose where to save results", self.output.text())
        if path:
            self.output.setText(path)

    def _reset(self):
        defaults = Settings()
        self.fps.setValue(defaults.fps)
        self.threshold.setValue(defaults.default_threshold)
        self.bin_minutes.setValue(defaults.bin_minutes)
        self.step_seconds.setValue(defaults.step_seconds)
        wanted = set(default_behaviors(self._available))
        for b, check in self.behavior_checks.items():
            check.setChecked(b in wanted)
        for spin in self.behavior_thresholds.values():
            spin.setValue(defaults.default_threshold)
        self.per_behavior_box.setChecked(False)
        self.output.clear()
        self.export_csv.setChecked(defaults.export_csv)
        self.alphabetical.setChecked(defaults.alphabetical_groups)
        if self.distance.isEnabled():
            self.distance.setChecked(defaults.distance_enabled)
        self.pixels_per_mm.setValue(defaults.pixels_per_mm)
        self.distance_unit.setCurrentText(defaults.distance_unit)

    # -------------------------------------------------------------- results
    def result_settings(self) -> Settings:
        default = self.threshold.value()
        thresholds = {}
        if self.per_behavior_box.isChecked():
            thresholds = {b: s.value() for b, s in self.behavior_thresholds.items()
                          if abs(s.value() - default) > 1e-9}
        chosen = [b for b, c in self.behavior_checks.items() if c.isChecked()]
        return Settings(
            fps=self.fps.value(),
            default_threshold=default,
            thresholds=thresholds,
            bin_minutes=self.bin_minutes.value(),
            step_seconds=self.step_seconds.value(),
            behaviors=chosen,
            behaviors_customized=set(chosen) != set(default_behaviors(self._available)),
            export_csv=self.export_csv.isChecked(),
            alphabetical_groups=self.alphabetical.isChecked(),
            # when no features.h5 exists the box is disabled: keep the user's earlier choice
            distance_enabled=self.distance.isChecked() if self.distance.isEnabled() else self._distance_saved,
            pixels_per_mm=self.pixels_per_mm.value(),
            distance_unit=self.distance_unit.currentText(),
        )

    def result_output_folder(self) -> str:
        return self.output.text().strip()
