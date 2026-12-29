"""Advanced options: identification, packages, driver paths, backups, diagnostics. No way around the checks."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QFileDialog, QPlainTextEdit, QTabWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..diagnostics import report
from ..platform import paths as paths_mod
from ..platform import system
from . import theme
from .widgets import ActionBar, Facts, button, content, label, mono_font, page_layout, row


def _tab() -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, theme.S3, 0, 0)
    lay.setSpacing(theme.S2)
    return w, lay


def _tree(*columns) -> QTreeWidget:
    t = QTreeWidget()
    t.setHeaderLabels(columns)
    t.setAlternatingRowColors(True)
    t.setRootIsDecorated(False)
    t.setUniformRowHeights(True)
    return t


class AdvancedPage(QWidget):
    closed = Signal()
    rescan = Signal()
    message = Signal(str)

    def __init__(self, services, worker, log_file: Path):
        super().__init__()
        self.s, self.worker, self.log_file = services, worker, log_file
        self.devices = []
        outer = page_layout(self)
        body, lay = content(spacing=theme.S2)
        outer.addWidget(body, 1)
        lay.addWidget(label("Advanced options", "title"))
        tabs = self.tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        w, col = _tab()
        self.choice = QComboBox()
        self.choice.setAccessibleName("Stagebox to use")
        self.choice.activated.connect(self._select)
        col.addLayout(row(self.choice, button("Scan again", self.rescan.emit), None))
        self.facts = Facts(key_width=140)
        col.addWidget(self.facts)
        col.addStretch(1)
        tabs.addTab(w, "Stagebox")

        w, col = _tab()
        tree = _tree("Package", "Version", "Build", "SHA-256")
        for p in services.registry.firmware:
            tree.addTopLevelItem(QTreeWidgetItem([p.name, p.version, p.build["commit"], p.sha256]))
        for p in services.registry.drivers:
            top = QTreeWidgetItem([p.name, p.version, p.build["commit"], f"{len(p.files)} files"])
            for f, h in p.files.items():
                child = QTreeWidgetItem([Path(f).name, "", "", h])
                child.setToolTip(0, f)
                child.setToolTip(3, h)
                top.addChild(child)
            tree.addTopLevelItem(top)
            top.setExpanded(True)
        tree.setRootIsDecorated(True)
        for c, width in enumerate((215, 70, 75)):
            tree.setColumnWidth(c, width)
        for i in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(i)
            for item in (top, *(top.child(k) for k in range(top.childCount()))):
                for c in (1, 2, 3):
                    item.setFont(c, mono_font())
        col.addWidget(tree, 1)
        col.addWidget(button("Verify embedded files", self.verify), 0, Qt.AlignLeft)
        tabs.addTab(w, "Packages")

        w, col = _tab()
        self.lv1 = Facts(key_width=140)
        col.addWidget(self.lv1)
        col.addStretch(1)
        tabs.addTab(w, "LV1")

        w, col = _tab()
        self.backups = _tree("Saved module", "Date", "LV1 version", "Backup")
        for c, width in enumerate((140, 130, 100)):
            self.backups.setColumnWidth(c, width)
        col.addWidget(self.backups, 1)
        col.addLayout(row(button("Export selected…", self._export_backup,
                                 tip="Backups may contain Waves files, do not share publicly."),
                          button("Open data folder", lambda: system.open_folder(services.paths.root),
                                 tip=str(services.paths.root)), None))
        self.portable = button("Keep data next to the application", self._portable,
                               tip="Copies backups, logs and settings to a folder beside the program, "
                                   "for example on a USB stick.")
        col.addWidget(self.portable, 0, Qt.AlignLeft)
        tabs.addTab(w, "Backups")

        w, col = _tab()
        self.log = QPlainTextEdit(readOnly=True, lineWrapMode=QPlainTextEdit.NoWrap)
        self.log.setFont(mono_font())
        self.log.setAccessibleName("Log of this session")
        col.addWidget(self.log, 1)
        col.addLayout(row(button("Save report…", self.export), button("Copy report", self.copy),
                          button("Open logs folder", lambda: system.open_folder(services.paths.logs)), None))
        tabs.addTab(w, "Diagnostics")
        self.bar = ActionBar()
        self.bar.say("Read-only information.")
        self.bar.add(button("Back", self.closed.emit))
        outer.addWidget(self.bar)
        tabs.currentChanged.connect(lambda i: self.refresh())

    def refresh(self) -> None:
        self._load_log()
        self.backups.clear()
        for b in self.s.backups.list():
            item = QTreeWidgetItem([b.data.get("name", ""), b.data.get("created", "").replace("T", " "),
                                    b.data.get("lv1_version", ""), b.id])
            item.setData(0, Qt.UserRole, b.id)
            self.backups.addTopLevelItem(item)
        p = self.s.paths
        self.portable.setVisible(not p.portable)

    def show_devices(self, devices, error) -> None:
        self.devices = devices or []
        keys = [d.key for d in self.devices]
        if keys != [self.choice.itemData(i) for i in range(self.choice.count())]:
            self.choice.clear()
            for d in self.devices:
                self.choice.addItem(f"{d.name}  {d.key}", d.key)
            if not keys:
                self.choice.addItem("None connected", None)
        self.choice.setEnabled(bool(keys))
        if self.s.selected_key in keys:
            self.choice.setCurrentIndex(keys.index(self.s.selected_key))
        d = next((d for d in self.devices if d.key == self.choice.currentData()), None)
        if not d:
            self.facts.set([("Connection", ("blocked", error.title) if error else ("muted", "No stagebox detected"))])
            return
        r = d.revision
        self.facts.set([
            ("USB identifiers", ("mono", f"{d.raw.vid:04X}:{d.raw.pid:04X}")),
            ("Product string", ("mono", d.raw.product or "(empty)")),
            ("Manufacturer string", ("mono", d.raw.manufacturer or "(empty)")), ("Serial", ("mono", d.raw.serial or "(none)")),
            ("Interface", ("mono", d.raw.path.decode("utf-8", "replace"))), ("Model", d.name),
            ("Revision", r.name if r else "Not recognised"),
            ("FPGA", ("mono", f"{r.fpga}, IDCODE {r.fpga_idcode:#010x}") if r else "Unknown"),
            ("Controller firmware", ("mono", d.controller_version or "Not reported over USB")),
            ("Programming", f"{d.definition.backend}, acknowledged block by block" if d.definition else "None"),
            ("Support", ("ok", "Supported") if d.supported else ("blocked", d.problem))])

    def show_lv1(self, info, error) -> None:
        if error:
            return self.lv1.set([("Status", error.title), ("Detail", error.detail or error.what)])
        lv1, _, running, problem, drivers = info
        self.lv1.set([("Version", ("mono", lv1.version)), ("Architecture", lv1.architecture or "Unknown"),
                      ("LV1 folder", str(lv1.folder)), ("Found by", lv1.origin),
                      ("Modules folder", str(lv1.modules_dir)),
                      *((f"{name} driver", st.label) for name, st in drivers.items()),
                      ("Running", ", ".join(running) or "No"),
                      ("Compatibility", problem.title if problem else "Accepted")])

    def _select(self) -> None:
        d = next((d for d in self.devices if d.key == self.choice.currentData()), None)
        if d and self.s.other_model(d):            # choosing a unit is choosing its model too
            self.s.choose_model(d.definition.id)
        self.s.selected_key = self.choice.currentData()
        self.rescan.emit()

    def verify(self) -> None:
        self.worker.submit(self.s.registry.verify_index, lambda bad, e: self.message.emit(
            e.title if e else f"Damaged: {', '.join(bad)}" if bad else "All embedded files are intact."))

    def _load_log(self) -> None:
        try:
            self.log.setPlainText(self.log_file.read_text("utf-8", errors="replace"))
            bar = self.log.verticalScrollBar()
            bar.setValue(bar.maximum())
        except OSError as e:
            self.log.setPlainText(str(e))

    def _report(self, then) -> None:
        self.worker.submit(lambda: report.render(report.collect(self.s, self.log_file)),
                           lambda text, e: self.message.emit(e.title) if e else then(text))

    def copy(self) -> None:
        def done(text):
            QGuiApplication.clipboard().setText(text)
            self.message.emit("Diagnostics copied to your clipboard.")
        self._report(done)

    def export(self) -> None:
        def done(text):
            f, _ = QFileDialog.getSaveFileName(self.window(), "Export diagnostic report", "OpenStagebox-diagnostics.txt",
                                               "Text (*.txt)")
            if f:
                self._write(lambda: Path(f).write_text(text, "utf-8"), f"Report saved to {f}")
        self._report(done)

    def _export_backup(self) -> None:
        item = self.backups.currentItem()
        if not item:
            return self.message.emit("Select a backup first.")
        backup = self.s.backups.get(item.data(0, Qt.UserRole))
        f, _ = QFileDialog.getSaveFileName(self, "Export backup", f"{backup.id}.zip", "Zip archive (*.zip)")
        if f:
            self._write(lambda: self.s.backups.export(backup, Path(f)), f"Backup saved to {f}")

    def _write(self, action, done: str) -> None:
        from ..core.errors import ManagerError
        try:
            action()
            self.message.emit(done)
        except OSError as e:
            self.message.emit(f"The file could not be written: {e.strerror or e}")
        except ManagerError as e:
            self.message.emit(f"{e.title}. {e.next_steps}")

    def _portable(self) -> None:
        """Creates the portable folder. Existing data is copied, the original stays where it is."""
        import shutil
        target = paths_mod.executable_dir() / paths_mod.PORTABLE_DIR
        self._write(lambda: shutil.copytree(self.s.paths.root, target, dirs_exist_ok=False),
                    f"Data copied to {target}. It is used from the next start.")
