"""Home page: device identification, operation, preflight checks, action bar."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QRadioButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..core.errors import ManagerError
from ..operations.driver import OPERATIONS
from ..operations.firmware import describe_record
from ..operations.models import MODELS
from ..platform import system
from ..platform.paths import resource_root
from . import theme
from .widgets import (ActionBar, Facts, StageboxPicture, StatusRow, button, clear, content, hint, label, line, mono,
                      page_layout, row, section)

# id, group, explanation (tooltip; empty: the one of the model), label of the action button
OPTIONS = (("install-firmware", "Stagebox firmware", "", "Install firmware"),
           ("restore-factory", "Stagebox firmware", "Return the stagebox to its factory software.", "Restore firmware"),
           ("install-driver", "Waves LV1 driver", "Add the stagebox to your existing LV1 installation.", "Install driver"),
           ("uninstall-driver", "Waves LV1 driver", "Remove the module of the stagebox from LV1.", "Uninstall driver"))
HARDWARE = ("Hardware compatibility", ("Stagebox detected", "Model and hardware revision", "Controller firmware"))
LV1 = ("Waves LV1 compatibility", ("Waves LV1 detected", "LV1 version", "Access to the modules folder"))
CLOSED = ("LV1 closed", ("LV1 closed",))
# One line of the home page sums up several checks of the operation.
LINES = {
    "install-firmware": (HARDWARE, ("Package integrity", ("Firmware integrity", "Firmware package",
                                                          "Firmware matches the stagebox")),
                         ("Backup and recovery", ("Backup", "Version"))),
    "install-driver": (LV1, CLOSED, ("Package integrity", ("Driver integrity",))),
    "restore-factory": (HARDWARE, ("Official Behringer file", ("Factory firmware file", "Firmware matches the stagebox"))),
    "uninstall-driver": (LV1, CLOSED, ("OpenStagebox driver and backup", ("OpenStagebox driver", "Original module"))),
}
FILE = "Factory firmware file"          # selected on the next page: not an obstacle here
FIXES = {"LV1_NOT_FOUND": "Locate LV1…", "MULTIPLE_DEVICES": "Select the stagebox...", "NO_PERMISSION": "Restart as administrator"}
DEVICE_KEYS = ("Connection", "Hardware", "Firmware", "Controller", "USB")


class HomePage(QWidget):
    start = Signal(str)                 # operation id
    lv1_folder = Signal(str)
    choose_device = Signal()
    model_changed = Signal()

    def __init__(self, services, worker):
        super().__init__()
        self.s, self.worker = services, worker
        self._devices, self._lv1, self._seen, self._op, self._code = None, None, None, None, None
        outer = page_layout(self)
        body, lay = content(spacing=theme.S3)
        outer.addWidget(body, 1)

        # 1. model, then device identification
        self.model = QComboBox()
        self.model.setAccessibleName("Stagebox model")
        for m in MODELS.values():
            self.model.addItem(m.name, m.id)
        self.model.activated.connect(self._choose_model)
        lay.addLayout(row(label("Stagebox", "key", wrap=False), self.model, None))
        dev = QHBoxLayout()
        dev.setSpacing(theme.S4)
        self.picture = StageboxPicture()
        dev.addWidget(self.picture, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(theme.S1)
        self.dev_title = label("Looking for a stagebox...", "title", wrap=False)
        self.dev_facts = Facts(key_width=72)
        col.addWidget(self.dev_title)
        col.addWidget(self.dev_facts)
        col.addStretch(1)
        dev.addLayout(col, 1)
        self.device_area = QWidget()
        self.device_area.setLayout(dev)
        rows = self.fontMetrics().lineSpacing() * (len(DEVICE_KEYS) + 1) + theme.S1 * len(DEVICE_KEYS) + 6
        self.device_area.setMinimumHeight(max(70, rows))       # no jump between states or models
        lay.addWidget(self.device_area)
        lay.addWidget(line())

        # 2. operation and 3. preflight checks, side by side
        lower = QWidget()
        cols = QGridLayout(lower)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setHorizontalSpacing(theme.S6)
        cols.setColumnStretch(0, 1)
        cols.setColumnStretch(1, 1)
        ops, ops_lay = section("Operation", spacing=theme.S1)
        self.group = QButtonGroup(self)
        self.cards, self._targets = {}, {}
        shown = [o for o in OPTIONS if not ("-driver" in o[0] and services.locator.platform != "win32")]
        heading = None
        for op_id, group, _, _ in shown:                 # the LV1 driver exists for Windows only
            if group != heading:
                heading = group
                g = label(group, "key")
                g.setContentsMargins(0, theme.S2 if ops_lay.count() > 1 else theme.S1, 0, 0)
                ops_lay.addWidget(g)
            b = QRadioButton(OPERATIONS[op_id].title)
            b.operation_id = op_id
            self.group.addButton(b)
            self.cards[op_id] = b
            ops_lay.addWidget(b)
            target = QWidget()
            QVBoxLayout(target).setContentsMargins(22, 0, 0, theme.S1)
            ops_lay.addWidget(target)
            self._targets[op_id] = target
        ops_lay.addStretch(1)
        cols.addWidget(ops, 0, 0)

        checks, checks_lay = section("Preflight checks", spacing=theme.S2)
        self.lines = [StatusRow(name_width=None) for _ in range(3)]
        for w in self.lines:
            checks_lay.addWidget(w)
        self.fix = button("", self._fix, "link")
        self.fix.hide()
        checks_lay.addWidget(self.fix, 0, Qt.AlignLeft)
        checks_lay.addStretch(1)
        cols.addWidget(checks, 0, 1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFocusPolicy(Qt.NoFocus)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(lower)
        lay.addWidget(area, 1)

        # 4. action bar
        self.bar = ActionBar()
        self.go = button("", lambda: self.start.emit(self.selected), "primary")
        self.bar.add(self.go)
        outer.addWidget(self.bar)

        self.cards["install-firmware"].setChecked(True)
        self.group.buttonToggled.connect(lambda b, on: self.recheck() if on else None)
        self.show_model()
        self._show_checks(None)

    @property
    def selected(self) -> str:
        return self.group.checkedButton().operation_id

    def _choose_model(self) -> None:
        """Another model: other package, other instructions, other checks. Nothing is written by this choice."""
        self.s.choose_model(self.model.currentData())
        self.show_model()
        self.model_changed.emit()

    def show_model(self) -> None:
        """Everything on this page that depends on the model alone."""
        m = MODELS[self.s.model]
        self.model.setCurrentIndex(self.model.findData(m.id))
        self.picture.load(resource_root() / "assets" / m.picture, m.picture_text)
        for op_id, _, detail, _ in OPTIONS:
            if op_id in self.cards:
                hint(self.cards[op_id], detail or m.purpose)
                clear(self._targets[op_id].layout())
                self._targets[op_id].layout().addLayout(self._target_line(op_id))
        self._show_targets()

    def _target_line(self, op_id: str) -> QHBoxLayout:
        """What the operation writes, under its radio button: real package data only."""
        lay = QHBoxLayout()
        lay.setSpacing(theme.S2)
        reg = self.s.registry
        if op_id == "install-firmware":
            p = reg.firmware_of(self.s.model)
            lay.addWidget(label(p.label, "secondary", wrap=False))
            code = mono(f"SHA-256 {p.sha256[:12]}")
            code.setProperty("role", "secondary")
            hint(code, p.sha256)
            lay.addWidget(code)
        elif op_id == "install-driver":
            p = self.s.driver.package
            lay.addWidget(label(p.label, "secondary", wrap=False))
            tried = ", ".join(p.validated_lv1_versions)
            lay.addWidget(label(f"for LV1 {tried or p.accepted_lv1_release}", "secondary", wrap=False))
        elif op_id == "restore-factory":
            lay.addWidget(label("Select the official Behringer update file in the next step", "secondary"))
        lay.addStretch(1)
        return lay

    def _show_targets(self) -> None:
        for op_id, w in self._targets.items():
            w.setVisible(op_id == self.selected)

    # -- state -----------------------------------------------------------------------------------

    def show_devices(self, devices, error: ManagerError | None) -> None:
        self._devices = (devices, error)
        model = MODELS[self.s.model]
        others = [d for d in devices or () if self.s.other_model(d)]
        devices = [d for d in devices or () if not self.s.other_model(d)]
        one = None
        if devices:
            one = next((d for d in devices if d.key == self.s.selected_key), devices[0] if len(devices) == 1 else None)
        self.picture.set(bool(one and not one.problem))
        hint(self.device_area, "" if devices or error else model.connect_more)
        if one:
            problem = ManagerError(one.problem) if one.problem else None
            self.dev_title.setText(one.name)
            record = self.s.state.device(one.key)
            raw = one.raw
            self.dev_facts.set([
                ("Connection", ("warning", "Connected but not ready. Please see the preflight checks") if problem else
                 ("ok", "Connected, USB update mode")),
                ("Hardware", one.revision.name if one.revision else "Revision not supported"),
                ("Firmware", describe_record(record)),
                ("Controller", ("mono", one.controller_version) if one.controller_version else "Not reported over USB"),
                ("USB", ("mono", f"{raw.vid:04X}:{raw.pid:04X}  {raw.serial or 'no serial'}")),
            ])
        elif devices:
            self.dev_title.setText(f"{len(devices)} stageboxes connected")
            self.dev_facts.set([("Connection", ("warning", "Several stageboxes. Please keep only one connected at a time")),
                                ("Select", "Device > Select stagebox...")])
        elif error:
            self.dev_title.setText(error.title)
            self.dev_facts.set([("Connection", ("blocked", "USB error")), ("Next", error.next_steps)])
        elif others:
            self.dev_title.setText(f"{others[0].name} connected")
            self.dev_facts.set([("Connection", ("warning", f"{model.name} is selected. Nothing can be written to the other model.")),
                                ("Select", f"Choose {others[0].name} in the list above, or connect the {model.short}.")])
        else:
            self.dev_title.setText(f"No {model.short} detected")
            self.dev_facts.set([("Connection", ("muted", "Not detected")), ("Connect", model.connect)])

    def show_lv1(self, info, error: ManagerError | None) -> None:
        """Last part of a refresh: run the checks again only if something changed."""
        self._lv1 = (info, error)
        devices, dev_error = self._devices or ((), None)
        seen = (self.s.model, self.s.selected_key, tuple((d.key, d.problem) for d in devices or ()), str(dev_error), str(info), str(error))
        if seen != self._seen:
            self._seen = seen
            self.recheck()

    def forget(self) -> None:
        """Something may have been installed or removed: the next refresh runs the checks."""
        self._seen = None

    def set_enabled(self, on: bool) -> None:
        """No other operation or model can be chosen while one runs."""
        self.model.setEnabled(on)
        for b in self.cards.values():
            b.setEnabled(on)

    def recheck(self) -> None:
        op = self._op = OPERATIONS[self.selected](self.s)
        self._show_targets()
        self.go.setText(next(o[3] for o in OPTIONS if o[0] == self.selected))
        self.go.setEnabled(False)
        lines = LINES[self.selected]
        for w, group in zip(self.lines, (*lines, *[None] * (3 - len(lines)))):
            w.setVisible(bool(group))
            if group:
                w.set(group[0], "checking")
        self.bar.say("Checking…")
        self.worker.submit(op.prepare, lambda plan, error: self._checked(op, plan, error))

    def _checked(self, op, plan, error) -> None:
        if op is self._op:
            self._show_checks(plan, error)

    def _show_checks(self, plan, error=None) -> None:
        checks = {c.title: c for c in plan.checks} if plan else {}
        blocked = [c for c in checks.values() if c.status == "blocked" and c.title != FILE]
        lines = LINES[self.selected]
        no_device = bool(plan and plan.error and plan.error.code == "NO_DEVICE")
        warned = 0
        for w, group in zip(self.lines, (*lines, *[None] * (3 - len(lines)))):
            w.setVisible(bool(group))
            if not group:
                continue
            found = [checks[t] for t in group[1] if t in checks]
            bad = next((c for c in found if c.status == "blocked"), None) or \
                next((c for c in found if c.status == "warning"), None)
            if bad and bad.title == FILE:
                w.set(group[0], "pending", "No file selected.")
            elif bad and no_device and bad.title == "Stagebox detected":
                w.set(group[0], "pending", "Waiting for a stagebox.")
            elif bad and bad.status == "warning":
                warned += 1
                w.set(group[0], "warning", bad.detail)
            elif bad:
                first = blocked and bad is blocked[0] and plan.error.title == bad.detail
                w.set(group[0], "blocked", bad.detail, plan.error.next_steps if first else "")
            elif found:
                w.set(group[0], "ok")
            else:
                w.set(group[0], "pending", "Needs a stagebox." if no_device else "")
        if error:
            self.lines[0].set(error.title, "blocked", error.next_steps)
        code = self._code = plan.error.code if plan and plan.error else None
        self.fix.setText(FIXES.get(code, ""))
        self.fix.setVisible(bool(self.fix.text()) and (code != "NO_PERMISSION" or system.WINDOWS and not system.is_elevated()))
        ready = bool(plan) and not error and not blocked
        self.go.setEnabled(ready)
        self._say(plan, error, ready, warned, no_device)

    def _say(self, plan, error, ready, warned, no_device) -> None:
        """One line that says what the button will do, or why it cannot."""
        if plan is None and error is None:
            return self.bar.say("Checking…")
        if error:
            return self.bar.say(error.title, "blocked")
        if no_device and not ready:
            return self.bar.say(f"Connect the {MODELS[self.s.model].short} in USB update mode.")
        if not ready:
            return self.bar.say(plan.error.title if plan.error else "Not ready.", "blocked")
        self.bar.say(f"Ready: {OPERATIONS[self.selected].title}." + (f" {warned} warning{'s' if warned > 1 else ''}."
                                                                     if warned else ""), "warning" if warned else "muted")

    def _fix(self) -> None:
        if self._code == "MULTIPLE_DEVICES":
            self.choose_device.emit()
        elif self._code == "NO_PERMISSION":
            if system.restart_elevated(self.s.paths.root):
                self.window().close()
        else:
            folder = QFileDialog.getExistingDirectory(self, "Select the folder that contains “eMotion LV1.exe”")
            if folder:
                self.lv1_folder.emit(folder)
