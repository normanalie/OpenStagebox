"""Home page: the stagebox, four operations, their live checks, one button."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.driver import OPERATIONS
from ..operations.firmware import describe_record
from ..platform import system
from ..platform.paths import resource_root
from .widgets import (CheckLine, Info, OperationCard, StageboxPicture, button, label, line, panel, row, scroll,
                      set_role)

HOW_TO_CONNECT = "Switch it on with USB connected"
HOW_MORE = ("1. Switch the stagebox off.\n2. Connect its USB port to this computer.\n3. Switch it on with the cable connected.\n"
            "A stagebox that was already on is not visible.")
CARDS = (("install-firmware", "chip", "Turn the SD8 into a SoundGrid stagebox", "Install firmware"),
         ("install-driver", "download", "Add the SD8 to your existing LV1 installation", "Install driver"),
         ("restore-factory", "history", "Return the stagebox to its factory software", "Restore firmware"),
         ("uninstall-driver", "remove", "Restore the original LV1 configuration", "Uninstall driver"))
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


class HomePage(QWidget):
    start = Signal(str)                 # operation id
    lv1_folder = Signal(str)
    choose_device = Signal()

    def __init__(self, services, worker):
        super().__init__()
        self.setObjectName("page")
        self.s, self.worker = services, worker
        self._devices, self._lv1, self._seen, self._op = None, None, None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 0)
        outer.setSpacing(12)
        area, lay = scroll()
        lay.setSpacing(9)
        outer.addWidget(area, 1)

        self.picture = StageboxPicture(resource_root() / "assets" / "sd8_soundgrid.png")
        lay.addWidget(self.picture)
        head = QHBoxLayout()
        head.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.dev_title = label("Looking for a stagebox…", "title")
        self.dev_state = label("USB", "pill-off", wrap=False)
        self.dev_info, self.dev_more = label("", "muted"), Info()
        col.addWidget(self.dev_title)
        col.addWidget(self.dev_state, 0, Qt.AlignLeft)
        info = row(self.dev_info, self.dev_more)
        info.setStretch(0, 1)
        col.addLayout(info)
        col.addStretch(1)
        head.addLayout(col, 1)
        lay.addLayout(head)
        lay.addSpacing(4)
        lay.addWidget(line())
        lay.addSpacing(2)
        lay.addWidget(label("SELECT OPERATION", "caps"))

        self.group = QButtonGroup(self)
        self.cards = {}
        for op_id, icon, detail, _ in CARDS:
            if op_id.endswith("-driver") and services.locator.platform != "win32":
                continue                # the LV1 driver exists for Windows only
            card = OperationCard(op_id, icon, OPERATIONS[op_id].title, detail)
            self.group.addButton(card)
            self.cards[op_id] = card
            lay.addWidget(card)
        self.cards["install-firmware"].setChecked(True)
        self.group.buttonToggled.connect(lambda card, on: self.recheck() if on else None)

        box, col = panel(margins=14, spacing=9)
        self.lines = [CheckLine() for _ in range(3)]
        for w in self.lines:
            col.addWidget(w)
        self.fix = button("", self._fix, "fix")
        self.fix.hide()
        col.addWidget(self.fix, 0, Qt.AlignLeft)
        lay.addWidget(box)
        lay.addStretch(1)
        self.go = button("", lambda: self.start.emit(self.selected), "primary")
        outer.addWidget(self.go)
        self._show_checks(None)

    @property
    def selected(self) -> str:
        return self.group.checkedButton().operation_id

    # -- state -----------------------------------------------------------------------------------

    def show_devices(self, devices, error: ManagerError | None) -> None:
        self._devices = (devices, error)
        one = None
        if devices:
            one = next((d for d in devices if d.key == self.s.selected_key), devices[0] if len(devices) == 1 else None)
        self.picture.set(bool(one and not one.problem))
        self.dev_more.set("" if devices or error else HOW_MORE)
        if one:
            problem = ManagerError(one.problem) if one.problem else None
            self.dev_title.setText(one.name)
            self.dev_state.setText("Connected" if not problem else "Not ready")
            set_role(self.dev_state, "pill-bad" if problem else "pill-on")
            info = [one.revision.name.split(" (")[0] if one.revision else "Revision not recognised"]
            if record := self.s.state.device(one.key):
                info.append(describe_record(record))
            self.dev_info.setText(" · ".join(info))
        elif devices:
            self.dev_title.setText(f"{len(devices)} stageboxes connected")
            self.dev_state.setText("Select one")
            set_role(self.dev_state, "pill-off")
            self.dev_info.setText("Only one is programmed at a time.")
        else:
            self.dev_title.setText(error.title if error else "No stagebox connected")
            self.dev_state.setText("Error" if error else "USB")
            set_role(self.dev_state, "pill-bad" if error else "pill-off")
            self.dev_info.setText(error.next_steps if error else HOW_TO_CONNECT)

    def show_lv1(self, info, error: ManagerError | None) -> None:
        """Last part of a refresh: run the checks again only if something changed."""
        self._lv1 = (info, error)
        devices, dev_error = self._devices or ((), None)
        seen = (self.s.selected_key, tuple((d.key, d.problem) for d in devices or ()), str(dev_error), str(info), str(error))
        if seen != self._seen:
            self._seen = seen
            self.recheck()

    def forget(self) -> None:
        """Something may have been installed or removed: the next refresh runs the checks."""
        self._seen = None

    def recheck(self) -> None:
        op = self._op = OPERATIONS[self.selected](self.s)
        self.go.setText(next(c[3] for c in CARDS if c[0] == self.selected))
        self.go.setEnabled(False)
        self.worker.submit(op.prepare, lambda plan, error: self._checked(op, plan, error))

    def _checked(self, op, plan, error) -> None:
        if op is self._op:
            self._show_checks(plan, error)

    def _show_checks(self, plan, error=None) -> None:
        checks = {c.title: c for c in plan.checks} if plan else {}
        blocked = [c for c in checks.values() if c.status == "blocked" and c.title != FILE]
        lines = LINES[self.selected]
        for w, group in zip(self.lines, (*lines, *[None] * (3 - len(lines)))):
            w.setVisible(bool(group))
            if not group:
                continue
            found = [checks[t] for t in group[1] if t in checks]
            bad = next((c for c in found if c.status == "blocked"), None) or \
                next((c for c in found if c.status == "warning"), None)
            if bad and bad.title == FILE:
                w.set(group[0], "off", more="You select it in the next step.")
            elif bad and plan.error and plan.error.code == "NO_DEVICE" and bad.title == "Stagebox detected":
                w.set(group[0], "off")                      # the header already says how to connect it
            elif bad:
                first = blocked and bad is blocked[0] and plan.error.title == bad.detail
                if bad.status == "warning":
                    w.set(group[0], "warning", more=bad.detail)
                else:
                    w.set(group[0], "blocked", bad.detail, plan.error.next_steps if first else "")
            else:
                w.set(group[0], "ok" if found else "off")
        if error:
            self.lines[0].set(error.title, "blocked", more=error.next_steps)
        code = plan.error.code if plan and plan.error else None
        self.fix.setText({"LV1_NOT_FOUND": "Locate LV1…", "MULTIPLE_DEVICES": "Select the stagebox…",
                          "NO_PERMISSION": "Restart as administrator"}.get(code, ""))
        self.fix.setVisible(bool(self.fix.text()) and (code != "NO_PERMISSION" or system.WINDOWS and not system.is_elevated()))
        self._code = code
        self.go.setEnabled(bool(plan) and not error and not blocked)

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
