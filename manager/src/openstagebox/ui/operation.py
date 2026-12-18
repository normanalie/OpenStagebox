"""Guided page shared by the five operations: check, confirm, run, result."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QPlainTextEdit, QStackedWidget, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.base import Job, Outcome
from ..operations.driver import OPERATIONS
from ..platform import system
from . import theme
from .widgets import (ActionBar, Confirmation, Facts, PortLed, StatusMark, StatusRow, button, clear, content, label, line,
                      mono, mono_font, page_layout, row, scroll, section)

log = logging.getLogger(__name__)
MARK = {Outcome.VERIFIED: "ok", Outcome.NEEDS_CHECK: "warning", Outcome.PARTIAL: "warning",
        Outcome.FAILED: "blocked", Outcome.CANCELLED: "neutral"}
WORD = {Outcome.VERIFIED: "Verified", Outcome.NEEDS_CHECK: "Check needed", Outcome.PARTIAL: "Partial",
        Outcome.FAILED: "Failed", Outcome.CANCELLED: "Cancelled"}
WAITING = {"NO_DEVICE", "LV1_RUNNING", "MULTIPLE_DEVICES"}     # solved by the user outside the Manager
ACTION = {"uninstall-driver": "Uninstall", "restore-factory": "Restore"}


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


def headline(status: str, text: str) -> QHBoxLayout:
    """Indicator and title of a result or an error."""
    mark = StatusMark(status, size=12)
    mark.set(status)
    lay = row(mark, label(text, "section"), spacing=theme.S2)
    lay.setStretch(1, 1)
    return lay


class OperationPage(QWidget):
    finished = Signal()
    diagnostics = Signal()
    line = Signal(str)

    def __init__(self, services, worker):
        super().__init__()
        self.s, self.worker = services, worker
        self.op = self.job = self.result = None
        self.file: Path | None = None
        self.running = self.critical = False
        self.offer_driver = False          # set by the window: LV1 is there and lacks the current driver
        outer = page_layout(self)
        body, lay = content(spacing=theme.S3)
        outer.addWidget(body, 1)
        self.title = label("", "title")
        lay.addWidget(self.title)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.bar = ActionBar()
        outer.addWidget(self.bar)

        # check + confirm
        review = QWidget()
        rl = QVBoxLayout(review)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(theme.S3)
        area, self.body = scroll(spacing=theme.S3)
        rl.addWidget(area, 1)
        self.confirm, self.confirm_body = section(spacing=theme.S1)     # always in view, next to the button
        self.confirm.hide()
        rl.addWidget(self.confirm)
        self.stack.addWidget(review)
        self.back = button("Back", self.leave)
        self.again = button("Check again", self.check)
        self.go = button("", self.run, "primary")

        # run
        run = QWidget()
        rl = QVBoxLayout(run)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(theme.S2)
        self.stage = label("", "section")
        self.count = mono("")
        self.caution = label("", "warning")
        rl.addWidget(self.stage)
        rl.addWidget(self.count)
        rl.addWidget(self.caution)
        self.details = button("Show technical details", self._toggle_details, "link")
        rl.addWidget(self.details, 0, Qt.AlignLeft)
        self.output = QPlainTextEdit(readOnly=True, maximumBlockCount=2000)
        self.output.setFont(mono_font())
        self.output.setAccessibleName("Technical details")
        self.output.hide()
        rl.addWidget(self.output, 1)
        rl.addStretch(0)
        self.stack.addWidget(run)
        self.cancel = button("Cancel", self._cancel)

        # result
        res = QWidget()
        rl = QVBoxLayout(res)
        rl.setContentsMargins(0, 0, 0, 0)
        area, self.outcome = scroll(spacing=theme.S4)
        rl.addWidget(area, 1)
        self.stack.addWidget(res)

        self.line.connect(self.output.appendPlainText)
        self._handler = LogView(self.line)
        worker.event.connect(self._progress)
        self._poll = QTimer(self, interval=2500)
        self._poll.timeout.connect(self._recheck)

    def _actions(self, *buttons) -> None:
        """Buttons of the action bar, primary last. Kept widgets are only detached, never deleted."""
        lay = self.bar.buttons
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None and w not in (self.back, self.again, self.go, self.cancel):
                w.hide()
                w.deleteLater()
            elif w is not None:
                w.hide()
        for b in buttons:
            lay.addWidget(b)
            b.show()

    # -- check and confirm -----------------------------------------------------------------------

    def open(self, operation_id: str) -> None:
        self.op_id = operation_id
        self.file = None
        self.check()

    def check(self) -> None:
        self.stack.setCurrentIndex(0)
        self.bar.progress.hide()
        cls = OPERATIONS[self.op_id]
        self.title.setText(cls.title)
        self.op = cls(self.s, self.file) if self.op_id == "restore-factory" else cls(self.s)
        self.go.setText(ACTION.get(self.op_id, "Install"))
        self.go.setEnabled(False)
        self.again.setEnabled(False)
        self.confirm.setEnabled(False)
        self._actions(self.back, self.again, self.go)
        self.bar.say("Checking…")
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
        self.acks = {}
        if error:
            self._poll.stop()
            self.body.addWidget(self._error_block(error))
            self.body.addStretch(1)
            self.bar.say(error.title, "blocked")
            return
        if self.op_id == "restore-factory":
            self.body.addWidget(self._file_block())
        no_file = self.op_id == "restore-factory" and not self.file
        if self.op_id == "complete-installation" or self.op_id == "install-firmware" and self.offer_driver:
            both = QCheckBox("Also install the Waves LV1 I/O driver")
            both.setChecked(self.op_id == "complete-installation")
            both.toggled.connect(self._with_driver)
            self.body.addWidget(both)
        if plan.error and not no_file:
            self.body.addWidget(self._error_block(plan.error))
        notes = [c for c in plan.checks if c.status == "warning" or c.status == "blocked" and c.detail != plan.error.title]
        if notes and not no_file:                  # passed checks stay in the log
            box, col = section(spacing=theme.S2)
            for c in notes:
                w = StatusRow(name_width=None)
                w.set(c.detail if c.status == "warning" else c.title, c.status, "" if c.status == "warning" else c.detail)
                col.addWidget(w)
            self.body.addWidget(box)
        if not no_file and plan.ready:
            box, col = section("Summary", spacing=theme.S2)
            facts = Facts(key_width=120)
            facts.set([(k, v) for k, v in plan.summary if k not in QUIET and v not in QUIET])
            col.addWidget(facts)
            self.body.addWidget(box)
        if plan.ready and plan.acknowledgements:
            self.confirm_body.addWidget(line())
            title = label("Before you start", "section")
            title.setContentsMargins(0, theme.S2, 0, theme.S1)
            self.confirm_body.addWidget(title)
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
        plan = self.op.plan if self.op else None
        ready = bool(plan and plan.ready)
        ticked = all(t.isChecked() for t in self.acks.values())
        self.go.setEnabled(ready and ticked)
        if not plan:
            return
        if self.op_id == "restore-factory" and not self.file:
            self.bar.say("Select the official Behringer file.")
        elif not ready:
            self.bar.say(plan.error.title if plan.error else "Not ready.", "blocked")
            if plan.error and plan.error.code in WAITING:
                self.bar.say(f"{plan.error.title}. Checked again every few seconds.", "blocked")
        elif not ticked:
            left = sum(not t.isChecked() for t in self.acks.values())
            self.bar.say(f"Confirm {left} statement{'s' if left > 1 else ''} to continue.")
        else:
            self.bar.say(f"Ready. {self.go.text()} starts the operation.")

    def _file_block(self) -> QWidget:
        box, col = section("Official Behringer file, version 3.1", spacing=theme.S2)
        col.addWidget(label("OpenStagebox Manager does not include Behringer firmware. Download “SD8/SD16 Firmware 3.1” "
                            "from the Behringer website, then select the .zip or the .exe here.", "secondary"))
        name = mono(self.file.name) if self.file else label("No file selected", "muted")
        col.addLayout(row(button("Select file…", self._choose_file), name, None))
        return box

    def _choose_file(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Official Behringer SD8/SD16 update", "", "Behringer update (*.zip *.exe)")
        if f:
            self.file = Path(f)
            self.check()

    def _error_block(self, e: ManagerError, after=False) -> QWidget:
        box, col = section(spacing=theme.S1)
        col.addLayout(headline("blocked", e.title))
        text = QVBoxLayout()
        text.setContentsMargins(theme.MARK + 10, 0, 0, 0)
        text.setSpacing(theme.S1)
        if after:
            text.addWidget(label(f"{e.what} {e.modified}", selectable=True))
        else:
            box.setToolTip(f"{e.what} {e.modified}")
        text.addWidget(label(e.next_steps, "muted", selectable=True))
        text.addWidget(mono(f"Code {e.code}"))
        if e.code == "NO_PERMISSION" and system.WINDOWS and not system.is_elevated():
            text.addWidget(button("Restart as administrator", self._elevate), 0, Qt.AlignLeft)
        col.addLayout(text)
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
        self.output.clear()
        self.show_running()
        self.window().operation_started()
        logging.getLogger().addHandler(self._handler)
        op, job, acks = self.op, self.job, set(self.acks)
        self.worker.submit(lambda: op.run(job, acks), self._finish)

    def show_running(self) -> None:
        """Run state of the page: progress in the action bar, Cancel as the only action."""
        self.bar.progress.setRange(0, 0)            # until the first measurable step
        self.bar.progress.show()
        self.bar.say("Starting…")
        self.cancel.setEnabled(True)
        self._actions(self.cancel)
        self.stack.setCurrentIndex(1)

    def _progress(self, e) -> None:
        self.critical = e.critical
        self.stage.setText(e.stage)
        self.bar.progress.setRange(0, e.total)
        self.bar.progress.setValue(e.done)
        counted = f"{e.done} of {e.total} blocks ({100 * e.done // e.total} %)" if e.total else ""
        self.count.setText(counted)
        self.bar.say(f"{e.stage}: {counted}" if counted else e.stage)
        self.cancel.setEnabled(not e.critical)
        self.cancel.setToolTip("This step cannot be interrupted." if e.critical else "")
        self.caution.setText(("Keep the power and the USB cable connected. This step cannot be interrupted."
                              if e.total else "This step cannot be interrupted.") if e.critical else "")

    def _cancel(self) -> None:
        if self.job and self.job.cancel():
            self.cancel.setEnabled(False)
            self.stage.setText("Cancelling…")
            self.bar.say("Cancelling at the next safe point…")

    def _toggle_details(self) -> None:
        shown = not self.output.isVisible()
        self.output.setVisible(shown)
        self.details.setText("Hide technical details" if shown else "Show technical details")

    # -- result ----------------------------------------------------------------------------------

    def _finish(self, result, error) -> None:
        logging.getLogger().removeHandler(self._handler)
        self.running = self.critical = False
        self.window().operation_ended()
        self.result = result
        self.bar.progress.hide()
        self.stack.setCurrentIndex(2)
        clear(self.outcome)
        if error:
            self.outcome.addWidget(self._error_block(error, after=True))
            self.outcome.addStretch(1)
            self.bar.say("The operation stopped with an error.", "blocked")
            return self._buttons(True, None)
        failed = result.outcome is Outcome.FAILED
        box, col = section(spacing=theme.S2)
        col.addLayout(headline(MARK[result.outcome], result.headline))
        for c in result.components:
            w = StatusRow()
            w.set(c.name, MARK[c.outcome], f"{c.detail} {c.error.modified}" if c.error else c.detail,
                  word=WORD[c.outcome])
            col.addWidget(w)
        self.outcome.addWidget(box)
        if result.next_steps:
            self.outcome.addWidget(self._steps(result.next_steps, failed))
        if result.device_key and self.op_id != "restore-factory":
            self.outcome.addWidget(self._led_block())
        self.outcome.addStretch(1)
        self.bar.say({Outcome.VERIFIED: "Verified.", Outcome.NEEDS_CHECK: "Start-up to check.",
                      Outcome.PARTIAL: "Completed in part.", Outcome.FAILED: "Failed.",
                      Outcome.CANCELLED: "Cancelled."}[result.outcome],
                     {Outcome.VERIFIED: "ok", Outcome.FAILED: "blocked"}.get(result.outcome, "warning"))
        self._buttons(result.outcome in (Outcome.FAILED, Outcome.PARTIAL), result)

    def _steps(self, steps: list[str], failed: bool) -> QWidget:
        box, col = section("Next steps", spacing=theme.S1)
        single = len(steps) == 1
        for i, t in enumerate(steps, 1):
            first, _, rest = t.partition(". ") if not failed else (t, "", "")
            line_ = QHBoxLayout()
            line_.setSpacing(theme.S2)
            if not single:
                n = label(f"{i}.", "muted", wrap=False)
                n.setFixedWidth(18)
                line_.addWidget(n, 0, Qt.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(label(first + "." if rest else first, selectable=True))
            if rest:
                text.addWidget(label(rest, "secondary", selectable=True))
            line_.addLayout(text, 1)
            col.addLayout(line_)
        return box

    def _led_block(self) -> QWidget:
        box, col = section("Port LEDs", spacing=theme.S2)
        for pattern, text, more in (
                ("green", "Port A: running", "Green with a short red flash: the firmware runs and waits for LV1. "
                                             "Steady green: LV1 uses the stagebox."),
                ("no-link", "Port A: no network", "The firmware runs, but nothing is connected to port A."),
                ("reserved", "Both ports: wrong selector position",
                 "The output selector is on A9-16. Change it, then switch the stagebox off and on.")):
            text_ = QVBoxLayout()
            text_.setSpacing(0)
            text_.addWidget(label(text))
            text_.addWidget(label(more, "secondary"))
            line_ = row(PortLed(pattern), spacing=theme.S2)
            line_.setAlignment(Qt.AlignTop)
            line_.addLayout(text_, 1)
            col.addLayout(line_)
        return box

    def _buttons(self, failed: bool, result) -> None:
        report = [button("Diagnostics", self.diagnostics.emit)] if failed else []
        if result and result.device_key:
            return self._actions(*report, button("Check later", self.leave), button("It does not start",
                                 lambda: self._startup(False)),
                                 button("The stagebox starts normally", lambda: self._startup(True), "primary"))
        if result and result.retry:
            return self._actions(*report, button("Done", self.leave), button("Try again", lambda: self.open(result.retry),
                                                                              "primary"))
        self._actions(*report, button("Done", self.leave, "primary"))

    def _startup(self, ok: bool) -> None:
        """Only the technician can see the stagebox start: record the answer, show what it means."""
        key, partial = self.result.device_key, self.result.outcome is Outcome.PARTIAL
        self.s.state.set_device(key, status="confirmed" if ok else "startup_failed")
        log.info("start-up reported by the user: %s", "normal" if ok else "failed")
        retry = self.result.retry
        clear(self.outcome)
        box, col = section(spacing=theme.S2)
        title = ("The stagebox does not start" if not ok else
                 "Firmware confirmed, LV1 driver still to install" if partial else "Installation confirmed"
                 if self.op_id != "restore-factory" else "Factory firmware confirmed")
        col.addLayout(headline("blocked" if not ok else "warning" if partial else "ok", title))
        col.addWidget(label(
            "Test every input, output, the gains and the clock before using the stagebox on a show." if ok else
            "The USB update mode is still available:\n"
            "1. Check that the USB cable was unplugged when you switched the stagebox on. With USB connected, it stays "
            "in update mode with its LEDs off.\n"
            "2. If it still does not start, switch it off, connect USB, switch it on and install the firmware again.\n"
            "3. If that fails too, use “Restore original firmware”.", selectable=True))
        self.outcome.addWidget(box)
        self.outcome.addStretch(1)
        self.bar.say("Start-up reported as normal." if ok else "Start-up reported as failed.", "ok" if ok else "blocked")
        if ok and partial:
            return self._actions(button("Done", self.leave), button("Install the LV1 driver", lambda: self.open(retry),
                                                                     "primary"))
        if not ok:
            return self._actions(button("Diagnostics", self.diagnostics.emit), button("Done", self.leave, "primary"))
        self._actions(button("Done", self.leave, "primary"))

    def leave(self) -> None:
        if self.running:
            return
        self._poll.stop()
        self.op = None
        clear(self.body)
        self.confirm.hide()
        self.finished.emit()
