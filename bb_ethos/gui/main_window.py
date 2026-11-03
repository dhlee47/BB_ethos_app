"""Main window: "table first" layout (SPEC section 7)."""

import os
from pathlib import Path

from PySide6.QtCore import QSortFilterProxyModel, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCompleter, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QStackedWidget, QStyledItemDelegate,
                               QTableView, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import io, pipeline
from ..core.grouping import GroupingState
from ..core.settings import Settings, default_behaviors
from . import store
from .flow_layout import FlowLayout
from .settings_dialog import SettingsDialog
from .table_model import SORT_ROLE, RecordingTableModel
from .workers import LengthCounter, Worker


class GroupDelegate(QStyledItemDelegate):
    """Group cell editor that suggests the group names already in use."""

    def __init__(self, names_fn, parent=None):
        super().__init__(parent)
        self._names = names_fn

    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        completer = QCompleter(self._names(), editor)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        editor.setCompleter(completer)
        return editor


class GroupTableView(QTableView):
    """Table with Excel-style copy, paste (into Group) and Delete (reset to auto)."""

    def __init__(self, window):
        super().__init__()
        self.win = window

    def _source_rows(self):
        proxy = self.model()
        rows = {proxy.mapToSource(i).row() for i in self.selectionModel().selectedIndexes()}
        return sorted(rows)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
        elif event.matches(QKeySequence.StandardKey.Copy):
            self.copy()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.win.reset_selected()
        else:
            super().keyPressEvent(event)

    def copy(self):
        indexes = sorted(self.selectionModel().selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not indexes:
            return
        lines, current, row = [], [], indexes[0].row()
        for i in indexes:
            if i.row() != row:
                lines.append("\t".join(current))
                current, row = [], i.row()
            current.append(str(i.data(Qt.ItemDataRole.DisplayRole) or ""))
        lines.append("\t".join(current))
        QApplication.clipboard().setText("\n".join(lines))

    def paste(self):
        proxy = self.model()
        src = proxy.sourceModel()
        text = QApplication.clipboard().text().replace("\r\n", "\n")
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        values = [ln.split("\t")[0].strip() for ln in lines]
        if not values:
            return
        selected = self.selectionModel().selectedIndexes()
        group_col = src.group_column
        rows = sorted({i.row() for i in selected if i.column() == group_col})
        if not rows:
            self.win.status("Click a cell in the Group column first, then paste.")
            return
        if len(values) == 1:
            targets, vals = rows, values * len(rows)
        else:
            targets = list(range(rows[0], min(rows[0] + len(values), proxy.rowCount())))
            vals = values[:len(targets)]
        pairs = [(proxy.mapToSource(proxy.index(r, 0)).row(), v) for r, v in zip(targets, vals)]
        src.set_groups(pairs)
        self.win.status(f"Pasted {len(pairs)} group name(s).")


class MainWindow(QMainWindow):
    def __init__(self, blocking: bool = False, load_saved: bool = True):
        super().__init__()
        self.blocking = blocking            # run background jobs inline (tests)
        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.resize(1040, 720)
        self.setAcceptDrops(True)

        saved = store.load() if load_saved else {"settings": Settings(), "last_folder": "", "output_folder": ""}
        self.settings: Settings = saved["settings"]
        self.output_folder: str = saved["output_folder"]
        self.folder: str = ""
        self.last_folder: str = saved["last_folder"]
        self.state: GroupingState | None = None
        self.model: RecordingTableModel | None = None
        self.available_behaviors: list = list(self.settings.behaviors)
        self.warnings: list = []
        self._worker = None
        self._counter = None
        self._last_output: Path | None = None

        self._build_ui()
        self._build_menu()
        self._update_settings_summary()
        self._update_counts()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        banner = QFrame()
        banner.setObjectName("banner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(18, 9, 18, 9)
        title = QLabel("BB ethos")
        title.setObjectName("bannerTitle")
        sub = QLabel("ethos output to Prism-ready tables")
        sub.setObjectName("bannerSub")
        bl.addWidget(title)
        bl.addStretch(1)
        bl.addWidget(sub)
        outer.addWidget(banner)

        content = QWidget()
        outer.addWidget(content, 1)
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(10)

        # 1. folder bar
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Data folder"))
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setPlaceholderText("No folder chosen yet")
        bar.addWidget(self.folder_edit, 1)
        self.change_btn = QPushButton("Change folder")
        self.change_btn.clicked.connect(self.choose_folder)
        bar.addWidget(self.change_btn)
        root.addLayout(bar)

        # 2. group-by chips
        self.groupby_box = QWidget()
        gb = QHBoxLayout(self.groupby_box)
        gb.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel("Group by")
        lbl.setObjectName("sectionLabel")
        lbl.setAlignment(Qt.AlignmentFlag.AlignTop)
        gb.addWidget(lbl)
        self.chip_host = QWidget()
        self.chip_layout = FlowLayout(self.chip_host)
        gb.addWidget(self.chip_host, 1)
        root.addWidget(self.groupby_box)
        self.hint = QLabel("Tick the variables that define your groups. To override one animal, "
                           "type in its Group cell. Paste a column from Excel into Group if you like.")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        # 3. table (or the empty state)
        self.stack = QStackedWidget()
        empty = QWidget()
        el = QVBoxLayout(empty)
        el.addStretch(1)
        msg = QLabel("Choose the folder that holds your ethos output,\nor drop it onto this window.")
        msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg.setObjectName("emptyMessage")
        el.addWidget(msg)
        big = QPushButton("Choose folder...")
        big.setObjectName("runButton")
        big.clicked.connect(self.choose_folder)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(big)
        row.addStretch(1)
        el.addLayout(row)
        el.addStretch(1)
        self.stack.addWidget(empty)

        self.table = GroupTableView(self)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.stack.addWidget(self.table)
        root.addWidget(self.stack, 1)

        # 4. groups strip
        gs = QHBoxLayout()
        lbl2 = QLabel("Groups")
        lbl2.setObjectName("sectionLabel")
        lbl2.setAlignment(Qt.AlignmentFlag.AlignTop)
        gs.addWidget(lbl2)
        self.group_host = QWidget()
        self.group_layout = FlowLayout(self.group_host)
        gs.addWidget(self.group_host, 1)
        self.groups_box = QWidget()
        self.groups_box.setLayout(gs)
        gs.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.groups_box)

        # 5. settings strip
        strip = QFrame()
        strip.setObjectName("settingsStrip")
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(10, 6, 10, 6)
        self.settings_label = QLabel()
        self.settings_label.setObjectName("hint")
        sl.addWidget(self.settings_label, 1)
        edit = QPushButton("Edit...")
        edit.clicked.connect(self.edit_settings)
        sl.addWidget(edit)
        root.addWidget(strip)

        # 6. bottom bar
        bottom = QHBoxLayout()
        self.count_label = QLabel()
        bottom.addWidget(self.count_label)
        bottom.addStretch(1)
        self.out_label = QLabel()
        self.out_label.setObjectName("hint")
        bottom.addWidget(self.out_label)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setMinimumWidth(220)
        bottom.addWidget(self.progress)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_run)
        bottom.addWidget(self.cancel_btn)
        self.run_btn = QPushButton("Run")
        self.run_btn.setObjectName("runButton")
        self.run_btn.clicked.connect(self.run)
        bottom.addWidget(self.run_btn)
        root.addLayout(bottom)

        # result line
        res = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        res.addWidget(self.status_label, 1)
        self.open_btn = QPushButton("Open output folder")
        self.open_btn.setObjectName("linkButton")
        self.open_btn.setFlat(True)
        self.open_btn.setVisible(False)
        self.open_btn.clicked.connect(self.open_output)
        res.addWidget(self.open_btn)
        root.addLayout(res)

    def _build_menu(self):
        mb = self.menuBar()
        file_menu = mb.addMenu("&File")
        self._action(file_menu, "Choose data folder...", self.choose_folder, QKeySequence.StandardKey.Open)
        file_menu.addSeparator()
        self._action(file_menu, "Save grouping...", self.save_grouping)
        self._action(file_menu, "Load grouping...", self.load_grouping)
        file_menu.addSeparator()
        self._action(file_menu, "Quit", self.close, QKeySequence.StandardKey.Quit)

        edit_menu = mb.addMenu("&Edit")
        self._action(edit_menu, "Set group for selected rows...", self.set_group_selected)
        self._action(edit_menu, "Reset selected rows to automatic", self.reset_selected)
        self._action(edit_menu, "Reset all groups to automatic", self.reset_all)
        edit_menu.addSeparator()
        self._action(edit_menu, "Use selected rows", lambda: self.use_selected(True))
        self._action(edit_menu, "Don't use selected rows", lambda: self.use_selected(False))
        edit_menu.addSeparator()
        self._action(edit_menu, "Settings...", self.edit_settings)

        help_menu = mb.addMenu("&Help")
        self._action(help_menu, "About", self.about)

    def _action(self, menu, text, slot, shortcut=None):
        act = QAction(text, self)
        if shortcut is not None:
            act.setShortcut(shortcut)
        act.triggered.connect(lambda checked=False: slot())
        menu.addAction(act)
        return act

    # --------------------------------------------------- messages (patchable)
    def info(self, title: str, text: str):
        QMessageBox.information(self, title, text)

    def warn(self, title: str, text: str):
        QMessageBox.warning(self, title, text)

    def error(self, title: str, text: str):
        QMessageBox.critical(self, title, text)

    def status(self, text: str):
        self.status_label.setText(text)

    # ------------------------------------------------------- background jobs
    def _run_worker(self, fn, on_success, on_failed=None, progress=None, on_cancel=None):
        if self.blocking:
            try:
                result = fn(progress=progress or (lambda *a: None), should_cancel=lambda: False)
            except io.DataError as exc:
                (on_failed or self._fail)(str(exc), "")
            else:
                on_success(result)
            return
        worker = Worker(fn, self)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failed or self._fail)
        if progress:
            worker.progress.connect(progress)
        if on_cancel:
            worker.cancelled.connect(on_cancel)
        self._worker = worker
        worker.start()

    def _fail(self, message: str, trace: str):
        self._set_running(False)
        if trace:
            log = store.config_dir() / "last_error.log"
            try:
                log.write_text(trace, encoding="utf-8")
                message += f"\n\nDetails were saved to:\n{log}"
            except OSError:
                pass
        self.error(APP_NAME, message)

    # --------------------------------------------------------------- folders
    def choose_folder(self):
        start = self.folder or self.last_folder or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Choose the folder that holds your ethos output", start)
        if path:
            self.load_folder(path)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if urls and os.path.isdir(urls[0].toLocalFile()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.load_folder(urls[0].toLocalFile())

    def load_folder(self, path: str):
        path = os.path.normpath(path)
        if self._counter is not None:
            self._counter.stop()
        self.status("Looking for recordings...")
        self.open_btn.setVisible(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        def job(progress, should_cancel):
            recs, w1 = io.find_recordings(Path(path))
            table = io.load_summaries(Path(path))
            w2 = io.attach_summary(recs, table)
            behaviors = io.read_behavior_names(recs[0].csv_path) if recs else []
            return recs, table, w1 + w2, behaviors

        def done(result):
            QApplication.restoreOverrideCursor()
            self._on_loaded(path, *result)

        def failed(message, trace):
            QApplication.restoreOverrideCursor()
            self._fail(message, trace)

        self._run_worker(job, done, failed)

    def _on_loaded(self, path, recs, table, warnings, behaviors):
        if not recs:
            self.status("")
            self.warn(APP_NAME, f"No ethos output (infer_labels_probs.csv) was found in:\n{path}\n\n"
                                f"I looked up to {io.MAX_DEPTH} folders deep. Choose the folder that contains "
                                f"your animal folders.")
            return
        self.folder = path
        self.folder_edit.setText(path)
        self.warnings = list(warnings)
        if behaviors:
            self.available_behaviors = behaviors
            if self.settings.behaviors_customized:
                keep = [b for b in self.settings.behaviors if b in behaviors]
                self.settings.behaviors = keep or default_behaviors(behaviors)
            else:
                self.settings.behaviors = default_behaviors(behaviors)
        self.state = GroupingState(recs, table.variables if table else [])
        self.state.alphabetical = self.settings.alphabetical_groups
        self.model = RecordingTableModel(self.state, self.settings.fps)
        self.model.changed.connect(self._on_changed)
        proxy = QSortFilterProxyModel(self)
        proxy.setSourceModel(self.model)
        proxy.setSortRole(SORT_ROLE)
        self.table.setModel(proxy)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        self._style_columns()
        self.table.setItemDelegateForColumn(
            self.model.group_column, GroupDelegate(lambda: [g for g, _ in self.state.groups_summary()], self.table))
        self.stack.setCurrentIndex(1)
        self._rebuild_chips()
        self._on_changed()
        self._update_settings_summary()
        note = f"{len(recs)} recordings found."
        if table is None:
            note += " No ethos_summary file was found, so type each animal's group (or paste a column)."
        elif warnings:
            note += " " + warnings[-1]
        self.status(note)
        store.save(self.settings, path, self.output_folder)

        if not self.blocking:
            self._counter = LengthCounter(recs, self)
            self._counter.counted.connect(self.model.set_length)
            self._counter.start()
        else:
            for rec in recs:
                self.model.set_length(rec.key, io.count_frames(rec.csv_path))

    def _style_columns(self):
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        group_col = self.model.group_column
        for col in range(self.model.columnCount()):
            mode = QHeaderView.ResizeMode.Stretch if col == group_col else QHeaderView.ResizeMode.ResizeToContents
            header.setSectionResizeMode(col, mode)
        header.setSortIndicatorShown(True)

    # ------------------------------------------------------- chips and strip
    def _rebuild_chips(self):
        self.chip_layout.clear()
        for name in self.state.chip_variables():
            chip = QPushButton(name)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(name in self.state.selected_vars)
            chip.toggled.connect(lambda on, n=name: self._toggle_variable(n, on))
            self.chip_layout.addWidget(chip)
        self.chip_host.updateGeometry()

    def _toggle_variable(self, name: str, on: bool):
        self.state.toggle_variable(name, on)
        self.model.refresh_all()

    def _on_changed(self):
        self._rebuild_group_strip()
        self._update_counts()

    def _rebuild_group_strip(self):
        self.group_layout.clear()
        if self.state is None:
            return
        for group, count in self.state.groups_summary():
            manual = any(self.state.is_manual(r) and self.state.group_of(r) == group
                         for r in self.state.recordings)
            btn = QPushButton(f"{group} ({count})")
            btn.setObjectName("groupChipManual" if manual else "groupChip")
            btn.setToolTip("Click to rename. Right-click for more. Give two groups the same name to merge them.")
            btn.clicked.connect(lambda checked=False, g=group: self.rename_group(g))
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda pos, g=group, b=btn: self._group_menu(g, b.mapToGlobal(pos)))
            self.group_layout.addWidget(btn)
        missing = len(self.state.unassigned())
        if missing:
            btn = QPushButton(f"No group yet ({missing})")
            btn.setObjectName("groupChipMissing")
            btn.setToolTip("Click to select these rows")
            btn.clicked.connect(self.select_unassigned)
            self.group_layout.addWidget(btn)
        if not self.state.groups_summary() and not missing:
            self.group_layout.addWidget(QLabel("(no groups yet)"))
        self.group_host.updateGeometry()

    def _group_menu(self, group: str, pos):
        menu = QMenu(self)
        menu.addAction("Rename...", lambda: self.rename_group(group))
        menu.addAction("Move earlier in the output", lambda: self._move_group(group, -1))
        menu.addAction("Move later in the output", lambda: self._move_group(group, +1))
        menu.addAction("Select its rows", lambda: self.select_group_rows(group))
        menu.exec(pos)

    def _move_group(self, group: str, delta: int):
        self.state.move_group(group, delta)
        self.settings.alphabetical_groups = False
        self._on_changed()

    def rename_group(self, group: str):
        text, ok = QInputDialog.getText(self, "Rename group",
                                        "New name (use an existing name to merge groups):", text=group)
        if ok and text.strip():
            self.state.rename_group(group, text)
            self.model.refresh_all()

    def select_group_rows(self, group: str):
        self._select_source_rows([i for i, r in enumerate(self.state.recordings)
                                  if self.state.group_of(r) == group])

    def select_unassigned(self):
        wanted = {r.key for r in self.state.unassigned()}
        self._select_source_rows([i for i, r in enumerate(self.state.recordings) if r.key in wanted])

    def _select_source_rows(self, rows):
        proxy = self.table.model()
        self.table.clearSelection()
        for r in rows:
            idx = proxy.mapFromSource(self.model.index(r, self.model.group_column))
            self.table.selectionModel().select(idx, self.table.selectionModel().SelectionFlag.Select)
        if rows:
            self.table.scrollTo(proxy.mapFromSource(self.model.index(rows[0], self.model.group_column)))

    # -------------------------------------------------- selection operations
    def selected_rows(self) -> list:
        proxy = self.table.model()
        if proxy is None:
            return []
        rows = {proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedIndexes()}
        return sorted(rows)

    def _table_menu(self, pos):
        if self.state is None:
            return
        menu = QMenu(self)
        menu.addAction("Set group for selected rows...", self.set_group_selected)
        menu.addAction("Reset selected rows to automatic", self.reset_selected)
        menu.addSeparator()
        menu.addAction("Use selected rows", lambda: self.use_selected(True))
        menu.addAction("Don't use selected rows", lambda: self.use_selected(False))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def set_group_selected(self):
        rows = self.selected_rows()
        if not rows:
            self.status("Select one or more rows first.")
            return
        text, ok = QInputDialog.getText(self, "Set group", f"Group name for {len(rows)} selected row(s):")
        if ok and text.strip():
            self.model.set_groups([(r, text) for r in rows])

    def reset_selected(self):
        rows = self.selected_rows()
        if rows:
            self.model.reset_rows(rows)

    def reset_all(self):
        if self.state is not None:
            self.state.reset_all()
            self.model.refresh_all()

    def use_selected(self, on: bool):
        rows = self.selected_rows()
        if rows:
            self.model.set_used(rows, on)

    # ------------------------------------------------------ save/load grouping
    def save_grouping(self):
        if self.state is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save grouping", str(Path(self.folder) / "grouping.csv"),
                                              "CSV files (*.csv)")
        if path:
            self.state.save_csv(Path(path))
            self.status(f"Saved grouping to {path}")

    def load_grouping(self):
        if self.state is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Load grouping", self.folder, "CSV files (*.csv)")
        if not path:
            return
        try:
            report = self.state.load_csv(Path(path))
        except (OSError, ValueError, KeyError) as exc:
            self.error(APP_NAME, f"That file couldn't be read as a grouping: {exc}")
            return
        self._rebuild_chips()
        self.model.refresh_all()
        self.status(f"Loaded grouping: {report['matched']} animals matched"
                    + (f", {report['unmatched']} not found in this folder." if report["unmatched"] else "."))

    # ---------------------------------------------------------------- settings
    def _distance_available(self) -> bool:
        return self.state is not None and any(r.features_path for r in self.state.recordings)

    def _distance_active(self) -> bool:
        return self.settings.distance_enabled and self._distance_available()

    def _update_settings_summary(self):
        s = self.settings
        if self.state is not None and hasattr(self, "model"):
            self.model.distance_on = self._distance_active()
            self.model.refresh_all()
        thr = f"threshold {s.default_threshold:g}"
        if s.thresholds:
            thr += " (some behaviors differ)"
        self.settings_label.setText(
            f"Settings: {s.fps:g} fps, {thr}, {s.bin_minutes:g} min bins, {s.step_seconds:g} s steps, "
            f"{len(s.behaviors)} behaviors"
            + (f", distance on ({s.pixels_per_mm:g} px/mm, {s.distance_label})" if self._distance_active() else ""))
        self.out_label.setText(f"Results go to: {self.output_folder}" if self.output_folder
                               else "Results go to: the data folder")

    def edit_settings(self):
        dialog = SettingsDialog(self.settings, self.available_behaviors, self.output_folder, self.folder, self,
                                  distance_available=self._distance_available())
        if dialog.exec():
            new = dialog.result_settings()
            problems = new.validate()
            if problems:
                self.warn(APP_NAME, " ".join(problems))
                return
            self.settings = new
            self.output_folder = dialog.result_output_folder()
            if self.state is not None:
                self.state.alphabetical = new.alphabetical_groups
                self.model.fps = new.fps
                self.model.refresh_all()
            self._update_settings_summary()
            store.save(self.settings, self.folder, self.output_folder)

    # --------------------------------------------------------------------- run
    def _update_counts(self):
        if self.state is None:
            self.count_label.setText("")
            return
        used = sum(1 for r in self.state.recordings if self.state.is_included(r))
        self.count_label.setText(f"{used} of {len(self.state.recordings)} selected")

    def resolve_output_dir(self) -> Path:
        if self.output_folder:
            return Path(self.output_folder)
        # default: the data folder itself; if that can't be written to, Documents
        for base in (Path(self.folder), Path.home() / "Documents" / "BB_ethos_results"):
            try:
                base.mkdir(parents=True, exist_ok=True)
                probe = base / ".write_test"
                probe.write_text("ok")
                probe.unlink()
                return base
            except OSError:
                continue
        raise io.DataError("Couldn't find a folder to save results in. Pick one in Settings.")

    def _set_running(self, running: bool):
        self.run_btn.setVisible(not running)
        self.cancel_btn.setVisible(running)
        self.progress.setVisible(running)
        self.cancel_btn.setEnabled(True)
        for w in (self.table, self.groupby_box, self.groups_box, self.change_btn):
            w.setEnabled(not running)
        if running:
            self.progress.setRange(0, 0)

    def run(self):
        if self.state is None:
            self.info(APP_NAME, "Choose a data folder first.")
            return
        self.state.alphabetical = self.settings.alphabetical_groups
        problems = self.settings.validate()
        if problems:
            self.warn(APP_NAME, " ".join(problems))
            return
        if not self.state.ordered_recordings() and not self.state.unassigned():
            self.warn(APP_NAME, "No recordings are selected. Tick Use for at least one recording.")
            return
        missing = self.state.unassigned()
        if missing:
            self.select_unassigned()
            self.warn(APP_NAME, f"{len(missing)} selected recording(s) have no group yet (highlighted in red). "
                                f"Type a group name for them, or untick Use.")
            return
        try:
            out_dir = self.resolve_output_dir()
        except io.DataError as exc:
            self.warn(APP_NAME, str(exc))
            return

        self.open_btn.setVisible(False)
        self._set_running(True)
        self.status("Starting...")
        state, settings, folder, warnings = self.state, self.settings, self.folder, list(self.warnings)

        def job(progress, should_cancel):
            return pipeline.run_and_export(state, settings, folder, out_dir, progress, should_cancel, warnings)

        def on_progress(done, total, name):
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.status(f"Read {done} of {total}: {name}")

        def on_done(result):
            paths, run_warnings = result
            self._set_running(False)
            self._last_output = out_dir
            self.status(f"Done. Wrote {len(paths)} workbooks to {out_dir}")
            self.open_btn.setVisible(True)
            extra = [w for w in run_warnings if w not in self.warnings]
            if extra:
                self.warn(APP_NAME, "Finished, with notes:\n\n" + "\n".join(extra))
            store.save(self.settings, self.folder, self.output_folder)

        def on_fail(message, trace):
            self._fail(message, trace)

        self._run_worker(job, on_done, on_fail, progress=on_progress, on_cancel=self._on_cancelled)

    def cancel_run(self):
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status("Cancelling after the current files finish...")

    def _on_cancelled(self):
        self._set_running(False)
        self.status("Cancelled. Nothing was written.")

    def open_output(self):
        if self._last_output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_output)))

    # ------------------------------------------------------------------- misc
    def about(self):
        self.info(f"About {APP_NAME}",
                  f"{APP_NAME} v{__version__}\n\nTurns ethos behavior-probability output into tables of "
                  f"cumulative, binned and total seconds and bouts, ready to paste into Prism.\n\n"
                  f"Settings are saved in {store.config_dir()}")

    def closeEvent(self, event):
        if self._counter is not None:
            self._counter.stop()
            self._counter.wait(2000)
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        store.save(self.settings, self.folder, self.output_folder)
        super().closeEvent(event)
