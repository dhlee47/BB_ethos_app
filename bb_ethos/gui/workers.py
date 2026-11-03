"""Background threads so the window never freezes."""

import traceback

from PySide6.QtCore import QThread, Signal

from ..core import io, pipeline


class Worker(QThread):
    """Run fn(progress=..., should_cancel=...) off the UI thread."""

    progress = Signal(int, int, str)
    succeeded = Signal(object)
    failed = Signal(str, str)        # plain-language message, technical traceback ("" if none)
    cancelled = Signal()

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            result = self._fn(progress=lambda d, t, n: self.progress.emit(d, t, n),
                              should_cancel=lambda: self._cancel)
        except pipeline.Cancelled:
            self.cancelled.emit()
        except io.DataError as exc:
            self.failed.emit(str(exc), "")
        except Exception:
            self.failed.emit("Something went wrong while running the analysis.", traceback.format_exc())
        else:
            self.succeeded.emit(result)


class LengthCounter(QThread):
    """Count frames per recording in the background (fills the Length column)."""

    counted = Signal(object, int)    # recording key, frames
    finished_all = Signal()

    def __init__(self, recordings: list, parent=None):
        super().__init__(parent)
        self._recs = list(recordings)
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        for rec in self._recs:
            if self._stop:
                return
            try:
                frames = io.count_frames(rec.csv_path)
            except OSError:
                continue
            self.counted.emit(rec.key, frames)
        self.finished_all.emit()
