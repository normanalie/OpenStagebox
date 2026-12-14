"""Guided page shared by the five operations: check, confirm, run, result."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QPlainTextEdit, QProgressBar, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..core.errors import ManagerError
from ..operations.base import Job, Outcome
from ..operations.driver import OPERATIONS
from ..platform import system
from .widgets import (CheckLine, Confirmation, Facts, PortLed, StatusMark, button, clear, hint, label, noted, panel, row,
                      scroll)

log = logging.getLogger(__name__)
MARK = {Outcome.VERIFIED: "ok", Outcome.NEEDS_CHECK: "warning", Outcome.PARTIAL: "warning",
        Outcome.FAILED: "blocked", Outcome.CANCELLED: "off"}
WAITING = {"NO_DEVICE", "LV1_RUNNING", "MULTIPLE_DEVICES"}     # solved by the user outside the Manager


# Shown in Advanced options and in the log, not needed to decide.
QUIET = {"Serial", "Controller firmware", "Driver folder", "Not readable over USB", "Nothing to restore", "Not installed",
         "No existing file is replaced"}


class LogView(logging.Handler):
    """Technical output, for the collapsible panel of the run page."""

    def __init__(self, signal):
        super().__init__(logging.DEBUG)
        self.signal = signal
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record):
        if record.name.startswith("openstagebox"):
            self.signal.emit(self.format(record))


class OperationPage(QWidget):
    finished = Signal()
    diagnostics = Signal()
    line = Signal(str)

    def __init__(self, services, worker):
        super().__init__()
        self.setObjectName("page")
        self.s, self.worker = services, worker
        self.op = self.job = self.result = None
        self.file: Path | None = None
        self.running = self.critical = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 12)
        lay.setSpacing(14)
        self.offer_driver = False          # set by the window: LV1 is there and lacks the current driver
        self.title = label("", "title")
        lay.addWidget(self.title)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        # check + confirm
        review = QWidget()
        rl = QVBoxLayout(review)
        rl.setContentsMargins(0, 0, 0, 0)
        area, self.body = scroll()
        rl.setSpacing(12)
        rl.addWidget(area, 1)
        self.confirm, self.confirm_body = panel(margins=12, spacing=2)     # always in view, next to the button
        rl.addWidget(self.confirm)
        self.back = button("Back", self.leave, "link")
        self.again = button("Check again", self.check, "link")
        self.go = button("", self.run, "primary")
        rl.addWidget(self.go)
        rl.addLayout(row(None, self.back, self.again, None))
        self.stack.addWidget(review)

        # run
        run = QWidget()
        rl = QVBoxLayout(run)
        rl.setContentsMargins(0, 0, 0, 0)
        box, col = panel(margins=22, spacing=14)
        self.stage, self.bar = label("", "section"), QProgressBar()
        self.bar.setTextVisible(False)
        self.count = label("", "muted")
        self.caution = label("")
        col.addWidget(self.stage)
        col.addWidget(self.bar)
        col.addWidget(self.count)
        col.addWidget(self.caution)
        rl.addWidget(box)
        self.details = button("Show technical details", self._toggle_details, "link")
        rl.addWidget(self.details, 0, Qt.AlignLeft)
        self.output = QPlainTextEdit(readOnly=True, maximumBlockCount=2000)
        self.output.setAccessibleName("Technical details")
        self.output.hide()
        rl.addWidget(self.output, 1)
        rl.addStretch(0)
        self.cancel = button("Cancel", self._cancel)
        rl.addWidget(self.cancel)
        self.stack.addWidget(run)

        # result
        res = QWidget()
        rl = QVBoxLayout(res)
        rl.setContentsMargins(0, 0, 0, 0)
        area, self.outcome = scroll()
        rl.setSpacing(12)
        rl.addWidget(area, 1)
        self.result_buttons = QVBoxLayout()
        self.result_buttons.setSpacing(6)
        rl.addLayout(self.result_buttons)
        self.stack.addWidget(res)

        self.line.connect(self.output.appendPlainText)
        self._handler = LogView(self.line)
        worker.event.connect(self._progress)
        self._poll = QTimer(self, interval=2500)
        self._poll.timeout.connect(self._recheck)

    # -- check and confirm -----------------------------------------------------------------------

    def open(self, operation_id: str) -> None:
        self.op_id = operation_id
        self.file = None
        self.check()

    def check(self) -> None:
        self.stack.setCurrentIndex(0)
        cls = OPERATIONS[self.op_id]
        self.title.setText(cls.title)
        self.op = cls(self.s, self.file) if self.op_id == "restore-factory" else cls(self.s)
        self.go.setEnabled(False)
        self.again.setEnabled(False)
        self.confirm.setEnabled(False)
        if not self.body.count():
            self.body.addWidget(label("Checking…", "muted"))
        op = self.op
        self.worker.submit(op.prepare, lambda plan, error: self._show_plan(op, plan, error))

    def _recheck(self) -> None:
        if self.isVisible() and self.stack.currentIndex() == 0 and self.worker.idle:
            self.check()

    def _show_plan(self, op, plan, error) -> None:
        if op is not self.op or not self.isVisible():
            return
        clear(self.body)
        clear(self.confirm_body)
        self.confirm.hide()
        self.again.setEnabled(True)
        self.go.setText({"uninstall-driver": "Uninstall", "restore-factory": "Restore"}.get(self.op_id, "Install"))
        if error:
            self._poll.stop()
            self.body.addWidget(self._error_panel(error))
            self.body.addStretch(1)
            return
        if self.op_id == "restore-factory":
            self.body.addWidget(self._file_panel())
        no_file = self.op_id == "restore-factory" and not self.file
        if self.op_id == "complete-installation" or self.op_id == "install-firmware" and self.offer_driver:
            both = QCheckBox("Also install the Waves LV1 I/O driver")
            both.setChecked(self.op_id == "complete-installation")
            both.toggled.connect(self._with_driver)
            self.body.addWidget(both)
        if plan.error and not no_file:
            self.body.addWidget(self._error_panel(plan.error))
        notes = [c for c in plan.checks if c.status == "warning" or c.status == "blocked" and c.detail != plan.error.title]
        if notes and not no_file:                  # passed checks stay in the log
            box, col = panel()
            for c in notes:
                w = CheckLine()
                w.set(c.detail if c.status == "warning" else c.title, c.status, "" if c.status == "warning" else c.detail)
                col.addWidget(w)
            self.body.addWidget(box)
        if not no_file and plan.ready:
            box, col = panel()
            facts = Facts()
            facts.set([(k, v) for k, v in plan.summary if k not in QUIET and v not in QUIET])
            col.addWidget(facts)
            self.body.addWidget(box)
        self.acks = {}
        if plan.ready:
            if plan.acknowledgements:
                self.confirm_body.addWidget(label("Before you start", "section"))
                for a in plan.acknowledgements:
                    tick = Confirmation(a.text, self._update_go)
                    self.acks[a.id] = tick.box
                    self.confirm_body.addWidget(tick)
                self.confirm.setEnabled(True)
                self.confirm.show()
        self.body.addStretch(1)
        self._update_go()
        self.setFocus()                            # not on “Back”, where it lands when the main button is disabled
        waiting = plan.error is not None and plan.error.code in WAITING
        self._poll.start() if waiting else self._poll.stop()

    def _with_driver(self, on: bool) -> None:
        self.op_id = "complete-installation" if on else "install-firmware"
        self.check()

    def _update_go(self) -> None:
        self.go.setEnabled(bool(self.op.plan and self.op.plan.ready and all(t.isChecked() for t in self.acks.values())))

    def _file_panel(self) -> QWidget:
        box, col = panel()
        col.addLayout(noted("Official Behringer file, version 3.1",
                            "OpenStagebox Manager does not include Behringer firmware. Download “SD8/SD16 Firmware 3.1” "
                            "from the Behringer website, then select the .zip or the .exe here.", "section"))
        name = label(self.file.name if self.file else "No file selected")
        col.addLayout(row(button("Select file…", self._choose_file, None if self.file else "primary"), name, None))
        return box

    def _choose_file(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Official Behringer SD8/SD16 update", "", "Behringer update (*.zip *.exe)")
        if f:
            self.file = Path(f)
            self.check()

    def _error_panel(self, e: ManagerError, after=False) -> QWidget:
        box, col = panel()
        mark = StatusMark()
        mark.set("blocked")
        col.addLayout(row(mark, label(e.title, "section"), spacing=10))
        hint(box, f"{e.what} {e.modified}")
        if after:
            col.addWidget(label(f"{e.what} {e.modified}"))
        col.addWidget(label(e.next_steps, "muted", selectable=True))
        if e.code == "NO_PERMISSION" and system.WINDOWS and not system.is_elevated():
            col.addWidget(button("Restart as administrator", self._elevate), 0, Qt.AlignLeft)
        return box

    def _elevate(self) -> None:
        if system.restart_elevated(self.s.paths.root):
            self.window().close()

    # -- run -------------------------------------------------------------------------------------

    def run(self) -> None:
        self._poll.stop()
        self.running, self.critical = True, False
        self.job = Job(self.worker.event.emit)
        self.stage.setText("Starting…")
        self.count.setText("")
        self.caution.setText("")
        self.bar.setRange(0, 0)
        self.output.clear()
        self.cancel.setEnabled(True)
        self.stack.setCurrentIndex(1)
        logging.getLogger().addHandler(self._handler)
        op, job, acks = self.op, self.job, set(self.acks)
        self.worker.submit(lambda: op.run(job, acks), self._finish)

    def _progress(self, e) -> None:
        self.critical = e.critical
        self.stage.setText(e.stage)
        self.bar.setRange(0, e.total)
        self.bar.setValue(e.done)
        self.count.setText(f"{e.done} of {e.total} blocks ({100 * e.done // e.total} %)" if e.total else "")
        self.cancel.setEnabled(not e.critical)
        self.cancel.setToolTip("This step cannot be interrupted." if e.critical else "")
        self.caution.setText(("Keep the power and the USB cable connected."
                              if e.total else "This step cannot be interrupted.") if e.critical else "")

    def _cancel(self) -> None:
        if self.job and self.job.cancel():
            self.cancel.setEnabled(False)
            self.stage.setText("Cancelling…")

    def _toggle_details(self) -> None:
        shown = not self.output.isVisible()
        self.output.setVisible(shown)
        self.details.setText("Hide technical details" if shown else "Show technical details")

    # -- result ----------------------------------------------------------------------------------

    def _finish(self, result, error) -> None:
        logging.getLogger().removeHandler(self._handler)
        self.running = self.critical = False
        self.window().notice.hide()
        self.result = result
        self.stack.setCurrentIndex(2)
        clear(self.outcome)
        clear(self.result_buttons)
        if error:
            self.outcome.addWidget(self._error_panel(error, after=True))
            self.outcome.addStretch(1)
            return self._buttons(True, None)
        failed = result.outcome is Outcome.FAILED
        box, col = panel(spacing=12)
        mark = StatusMark(size=26)
        mark.set(MARK[result.outcome])
        col.addLayout(row(mark, label(result.headline, "title"), spacing=12))
        for c in result.components:
            m = StatusMark()
            m.set(MARK[c.outcome])
            text = QVBoxLayout()
            text.setSpacing(1)
            if c.error:
                text.addWidget(label(c.name))
                text.addWidget(label(f"{c.detail} {c.error.modified}", "muted"))
            else:
                text.addLayout(noted(c.name, c.detail))
            line = QHBoxLayout()
            line.setSpacing(10)
            line.addWidget(m, 0, Qt.AlignTop)
            line.addLayout(text, 1)
            col.addLayout(line)
        self.outcome.addWidget(box)
        if result.next_steps:
            box, col = panel()
            col.addWidget(label("Next steps", "section"))
            for i, t in enumerate(result.next_steps, 1):
                single = len(result.next_steps) == 1
                line = QHBoxLayout()
                line.setSpacing(10)
                if not single:
                    line.addWidget(label(f"{i}.", "muted", wrap=False), 0, Qt.AlignTop)
                first, _, rest = t.partition(". ") if not failed else (t, "", "")     # the reasons are on hover
                line.addLayout(noted(first + "." if rest else first, rest), 1)
                col.addLayout(line)
            self.outcome.addWidget(box)
        if result.device_key and self.op_id != "restore-factory":
            self.outcome.addWidget(self._led_panel())
        self.outcome.addStretch(1)
        self._buttons(result.outcome in (Outcome.FAILED, Outcome.PARTIAL), result)

    def _led_panel(self) -> QWidget:
        box, col = panel()
        col.addWidget(label("Port LEDs", "section"))
        for pattern, text, more in (
                ("green", "Port A: running", "Green with a short red flash: the firmware runs and waits for LV1. "
                                             "Steady green: LV1 uses the stagebox."),
                ("no-link", "Port A: no network", "The firmware runs, but nothing is connected to port A."),
                ("reserved", "Both ports: wrong selector position",
                 "The output selector is on A9-16. Change it, then switch the stagebox off and on.")):
            line = row(PortLed(pattern), spacing=10)
            line.addLayout(noted(text, more), 1)
            col.addLayout(line)
        return box

    def _links(self, *links) -> None:
        self.result_buttons.addLayout(row(None, *links, None))

    def _buttons(self, failed: bool, result) -> None:
        add = self.result_buttons.addWidget
        report = [button("Diagnostics", self.diagnostics.emit, "link")] if failed else []
        if result and result.device_key:
            add(button("The stagebox starts normally", lambda: self._startup(True), "primary"))
            add(button("It does not start", lambda: self._startup(False)))
            return self._links(button("Check later", self.leave, "link"), *report)
        if result and result.retry:
            add(button("Try again", lambda: self.open(result.retry), "primary"))
            return self._links(button("Done", self.leave, "link"), *report)
        add(button("Done", self.leave, "primary"))
        if report:
            self._links(*report)

    def _startup(self, ok: bool) -> None:
        """Only the technician can see the stagebox start: record the answer, show what it means."""
        key, partial = self.result.device_key, self.result.outcome is Outcome.PARTIAL
        self.s.state.set_device(key, status="confirmed" if ok else "startup_failed")
        log.info("start-up reported by the user: %s", "normal" if ok else "failed")
        retry = self.result.retry
        clear(self.outcome)
        clear(self.result_buttons)
        box, col = panel(spacing=12)
        mark = StatusMark(size=26)
        mark.set("blocked" if not ok else "warning" if partial else "ok")
        title = ("The stagebox does not start" if not ok else
                 "Firmware confirmed, LV1 driver still to install" if partial else "Installation confirmed"
                 if self.op_id != "restore-factory" else "Factory firmware confirmed")
        col.addLayout(row(mark, label(title, "title"), spacing=12))
        col.addWidget(label(
            "Test every input, output, the gains and the clock before using the stagebox on a show." if ok else
            "The USB update mode is still available:\n"
            "1. Check that the USB cable was unplugged when you switched the stagebox on. With USB connected, it stays "
            "in update mode with its LEDs off.\n"
            "2. If it still does not start, switch it off, connect USB, switch it on and install the firmware again.\n"
            "3. If that fails too, use “Restore original firmware”."))
        self.outcome.addWidget(box)
        self.outcome.addStretch(1)
        if ok and partial:
            self.result_buttons.addWidget(button("Install the LV1 driver", lambda: self.open(retry), "primary"))
            return self._links(button("Done", self.leave, "link"))
        self.result_buttons.addWidget(button("Done", self.leave, "primary"))
        if not ok:
            self._links(button("Diagnostics", self.diagnostics.emit, "link"))

    def leave(self) -> None:
        if self.running:
            return
        self._poll.stop()
        self.op = None
        clear(self.body)
        self.confirm.hide()
        self.finished.emit()
