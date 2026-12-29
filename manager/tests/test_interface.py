"""Graphical interface driven without a screen, on the SIMULATED stagebox and LV1.

OPENSTAGEBOX_SHOTS=folder saves a picture of each state for visual review."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QFileDialog, QLabel, QPushButton  # noqa: E402

from openstagebox.operations import firmware  # noqa: E402
from openstagebox.platform import system  # noqa: E402
from openstagebox.ui.main import MainWindow, create_app  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

SHOTS = os.environ.get("OPENSTAGEBOX_SHOTS")


class Driver:
    def __init__(self, window):
        self.w, self.op = window, window.operation

    def wait(self, until=lambda: False, ms=8000):
        loop, t = QEventLoop(), QTimer()
        left = [ms]

        def tick():
            left[0] -= 10
            if until() or left[0] <= 0:
                loop.quit()
        t.timeout.connect(tick)
        t.start(10)
        loop.exec()
        t.stop()
        return until()

    def idle(self):
        assert self.wait(lambda: self.w.worker.idle)
        self.wait(ms=40)                   # let Qt show the new widgets

    def shot(self, name):
        self.wait(ms=60)
        if SHOTS:
            Path(SHOTS).mkdir(exist_ok=True, parents=True)
            self.w.grab().save(f"{SHOTS}/{name}.png")

    def text(self):
        return "\n".join(x.text() for x in self.w.findChildren(QLabel) if x.isVisible())

    def click(self, name):
        b = next(b for b in self.w.findChildren(QPushButton) if b.isVisible() and name in (b.text(), b.accessibleName()))
        assert b.isEnabled(), name
        b.click()
        self.idle()

    def select(self, operation_id):
        self.w.home.cards[operation_id].click()
        self.idle()

    def model(self, name):
        box = self.w.home.model
        box.setCurrentIndex(box.findText(name))
        box.activated.emit(box.currentIndex())            # what a click in the list does
        self.idle()
        self.idle()

    def open(self, operation_id):
        self.select(operation_id)
        self.click(self.w.home.go.text())

    def accept_all(self):
        for c in self.op.findChildren(QCheckBox):
            if c.isVisible() and c in self.op.acks.values():
                c.setChecked(True)


@pytest.fixture
def gui(services, monkeypatch, request):
    app = create_app()
    if sys.platform == "darwin":
        font = QFont("Helvetica Neue")
        font.setPixelSize(13)                     # same size as the application, fixed family for stable pictures
        app.setFont(font)
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda k, v, t: errors.append(v))
    log = services.paths.logs / "x.log"
    log.write_text("SIMULATED session\n")
    w = MainWindow(services, log, poll=False)
    w.show()
    d = Driver(w)
    d.idle()
    yield d
    w.operation.running = False
    w.close()
    assert not errors


def test_home(gui, usb, unit, lv1):
    home = gui.w.home
    assert "Behringer SD8" in gui.text() and "Connected" in gui.text() and home.go.isEnabled()
    assert [w.mark._status for w in home.lines] == ["ok", "ok", "warning"], "no backup is possible: never shown as passed"
    assert [w.state.text() for w in home.lines] == ["Passed", "Passed", "Warning"], "the state is written, not only coloured"
    assert "Going back needs the Behringer file" in home.lines[2].detail.text() and "SoundGrid" in home.cards["install-firmware"].toolTip()
    assert home.bar.status.text_full() == "Ready: Install OpenStagebox firmware. 1 warning."
    gui.shot("home")
    gui.select("uninstall-driver")
    assert "is not installed" in gui.text() and not home.go.isEnabled()
    gui.shot("home-uninstall")
    gui.select("restore-factory")
    assert "No file selected" in home.lines[1].detail.text() and home.lines[1].mark._status == "pending"
    assert home.go.isEnabled()
    gui.shot("home-restore")
    gui.select("install-driver")
    assert home.go.isEnabled() and home.go.text() == "Install driver"
    gui.shot("home-driver")


def test_home_without_stagebox(gui, usb):
    gui.w.resize(gui.w.minimumSize())
    gui.shot("home-small")
    gui.w.resize(720, 540)
    usb.devices.clear()
    gui.w.refresh()
    gui.idle()
    gui.idle()
    assert "No SD8 detected" in gui.text() and not gui.w.home.go.isEnabled()
    assert {w.mark._status for w in gui.w.home.lines} == {"pending"}, "pending, never passed, without a stagebox"
    gui.shot("home-empty")
    usb.devices[:] = [SimulatedStagebox("SD8  01.03")]
    gui.w.refresh()
    gui.idle()
    gui.idle()
    assert "Behringer 3.x update first" in gui.text() and not gui.w.home.go.isEnabled()
    gui.shot("home-outdated")
    gui.select("restore-factory")
    assert gui.w.home.go.isEnabled(), "this operation is the way out"


def test_lv1_cards_exist_on_windows_only(services, monkeypatch):
    create_app()
    services.locator.platform = "darwin"
    w = MainWindow(services, services.paths.logs / "x.log", poll=False)
    assert list(w.home.cards) == ["install-firmware", "restore-factory"]
    w.close()


def test_documentation_is_embedded(gui):
    from PySide6.QtWidgets import QTextBrowser
    gui.w.action("User guide").trigger()
    gui.idle()
    assert "Before any firmware change" in gui.w.findChild(QTextBrowser).toPlainText()
    gui.shot("documentation")
    gui.click("Back")
    gui.w.action("Diagnostics...").trigger()
    gui.idle()
    assert "SIMULATED session" in gui.w.advanced.log.toPlainText()


def test_complete_installation(gui, unit, lv1):
    gui.open("install-firmware")
    gui.op.findChild(QCheckBox).click()
    gui.idle()
    assert gui.op.op_id == "complete-installation"
    assert not gui.op.go.isEnabled()
    gui.shot("confirm")
    gui.accept_all()
    assert gui.op.go.isEnabled()
    states = []
    gui.w.worker.event.connect(lambda e: states.append((gui.op.cancel.isEnabled(), gui.w.close())) if e.critical else None)
    gui.click("Install")
    assert unit.restarted and lv1.bundle.exists()
    assert states and not any(a or b for a, b in states), "no cancel and no close while programming"
    assert all(a.isEnabled() for a in gui.w._busy), "menus are available again after the operation"
    assert "Check that the stagebox starts" in gui.text()
    gui.shot("result")
    gui.click("The stagebox starts normally")
    assert "Installation confirmed" in gui.text()
    assert gui.w.s.state.device(unit.info["serial_number"])["status"] == "confirmed"
    gui.shot("confirmed")
    gui.click("Done")
    assert "start-up confirmed" in gui.text()


def test_progress_page(gui):
    gui.open("install-firmware")
    from openstagebox.operations.base import Event
    gui.op.show_running()
    gui.op._progress(Event("Writing firmware", 120, 291, True))
    gui.op._toggle_details()
    gui.op.output.appendPlainText("12:00:01 page 0x1078 acknowledged (simulated)")
    gui.shot("progress")


def test_blocked_then_solved(gui, usb, unit):
    usb.devices.clear()
    gui.w.home.start.emit("install-firmware")      # unplugged just after the click
    gui.idle()
    assert "No stagebox detected" in gui.text() and not gui.op.go.isEnabled() and gui.op._poll.isActive()
    gui.shot("blocked")
    usb.devices.append(unit)
    gui.op._recheck()
    gui.idle()
    assert "Before you start" in gui.text() and not gui.op._poll.isActive()


def test_failure_page(gui, unit):
    unit.unplug_after = 2000
    gui.open("install-firmware")
    gui.accept_all()
    gui.click("Install")
    assert "partly written" in gui.text() and "successful" not in gui.text().lower()
    gui.shot("failure")
    gui.click("Try again")
    assert "No stagebox detected" in gui.text()


def test_partial_result(gui, lv1):
    gui.open("install-firmware")
    gui.op.findChild(QCheckBox).click()
    gui.idle()
    assert gui.op.op_id == "complete-installation"
    gui.accept_all()
    gui.w.worker.event.connect(lambda e: None)
    real = gui.op.op.driver.driver.install
    gui.op.op.driver.driver.install = lambda _: (_ for _ in ()).throw(firmware.ManagerError("NO_PERMISSION"))
    gui.click("Install")
    gui.op.op.driver.driver.install = real
    assert "Firmware written, LV1 driver not installed" in gui.text()
    gui.shot("partial")
    gui.click("The stagebox starts normally")
    gui.click("Install the LV1 driver")
    gui.click("Install")
    assert "SD8 driver installed" in gui.text()


def test_factory_restore(gui, unit, factory_file, monkeypatch):
    gui.open("restore-factory")
    assert "No file selected" in gui.text() and not gui.op.go.isEnabled()
    gui.shot("factory")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(factory_file[0]), ""))
    gui.click("Select file…")
    gui.accept_all()
    gui.shot("factory-ready")
    gui.click("Restore")
    assert "Factory firmware written" in gui.text() and unit.loaded_image(510716) == factory_file[1]


def test_driver_round_trip(gui, lv1):
    gui.open("install-driver")
    gui.shot("driver")
    gui.click("Install")
    assert "SD8 driver installed" in gui.text()
    gui.click("Done")
    gui.open("uninstall-driver")
    gui.click("Uninstall")
    assert "SD8 driver removed" in gui.text() and not lv1.bundle.exists()


def test_s16_driver_round_trip(gui, lv1):
    gui.model("Behringer S16")
    gui.open("install-driver")
    gui.shot("driver-s16")
    gui.click("Install")
    assert "S16 driver installed" in gui.text() and lv1.s16.exists() and not lv1.bundle.exists()
    gui.click("Done")
    gui.idle()
    assert "S16: driver 1.0.1.0" in gui.w.lv1_state.text() and "SD8" not in gui.w.lv1_state.text()
    gui.open("uninstall-driver")
    gui.click("Uninstall")
    assert "S16 driver removed" in gui.text() and not lv1.s16.exists()


def test_advanced(gui, usb, unit, monkeypatch, tmp_path):
    usb.devices.append(SimulatedStagebox(serial="SIM0000000000002"))
    gui.w.refresh()
    gui.idle()
    assert "2 stageboxes connected" in gui.text()
    gui.w.action("Advanced options...").trigger()
    gui.idle()
    adv = gui.w.advanced
    adv.choice.setCurrentIndex(1)
    adv._select()
    gui.idle()
    assert gui.w.s.selected_key == "SIM0000000000002"
    for i in range(adv.tabs.count()):
        adv.tabs.setCurrentIndex(i)
        gui.shot(f"advanced-{i}")
    adv.tabs.setCurrentIndex(1)
    gui.click("Verify embedded files")
    assert "intact" in gui.w.statusBar().currentMessage()
    adv.tabs.setCurrentIndex(adv.tabs.count() - 1)
    gui.click("Copy report")
    out = tmp_path / "r.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    adv.tabs.setCurrentIndex(adv.tabs.count() - 1)
    gui.click("Save report…")
    assert "SIM0000000000002" in out.read_text("utf-8")


def test_keyboard(gui):
    from PySide6.QtTest import QTest
    home = gui.w.home
    gui.w.activateWindow()
    home.cards["install-firmware"].setFocus()
    QTest.keyClick(home.cards["install-firmware"], Qt.Key_Down)
    gui.idle()
    assert home.selected == "restore-factory"
    QTest.keyClick(home.go, Qt.Key_Return)
    gui.idle()
    assert gui.w.pages.currentWidget() is gui.op
    QTest.keyClick(gui.w, Qt.Key_Escape)
    gui.op.leave()
    assert gui.w.pages.currentWidget() is home
    assert system.description()


def test_model_list_shows_one_stagebox_at_a_time(gui, usb, unit, s16_unit):
    home = gui.w.home
    assert [home.model.itemText(i) for i in range(home.model.count())] == ["Behringer SD8", "Behringer S16"]
    assert "OpenStagebox for SD8 1.1.2" in gui.text() and "S16" not in gui.text()
    usb.devices[:] = [s16_unit]
    gui.w.refresh()
    gui.idle()
    gui.idle()
    assert "Behringer S16 connected" in gui.text() and "Behringer SD8 is selected" in gui.text()
    assert home.model.currentText() == "Behringer SD8", "the list never changes by itself"
    assert not home.go.isEnabled()
    gui.shot("home-other-model")
    gui.model("Behringer S16")
    text = gui.text()
    assert "OpenStagebox for S16 1.1.1" in text and "SD8" not in text and "Not reported over USB" in text
    assert home.go.isEnabled() and "S16" in home.picture.accessibleName()
    gui.shot("home-s16")
    gui.click(home.go.text())
    assert "Behringer S16: install OpenStagebox firmware" in gui.text() and "official Behringer firmware 3.1" in gui.text()
    gui.shot("confirm-s16")
    gui.accept_all()
    gui.click("Install")
    assert s16_unit.restarted and not unit.reports
    assert "without holding CONFIG" in gui.text() and "Port LEDs" not in gui.text() and "A1-8" not in gui.text()
    gui.shot("result-s16")
    gui.click("It does not start")
    assert "CONFIG" in gui.text()
    gui.click("Done")
    usb.devices.clear()
    gui.w.refresh()
    gui.idle()
    gui.idle()
    assert "No S16 detected" in gui.text() and "Hold CONFIG" in gui.text()
    gui.shot("home-s16-empty")
    gui.select("restore-factory")
    gui.w.open_operation("restore-factory")
    gui.idle()
    assert "S16 Firmware 3.1" in gui.text()


def test_model_list_is_locked_during_an_operation(gui):
    gui.open("install-firmware")
    gui.accept_all()
    states = []
    gui.w.worker.event.connect(lambda e: states.append(gui.w.home.model.isEnabled()) if e.critical else None)
    gui.click("Install")
    assert states and not any(states) and gui.w.home.model.isEnabled()


def test_choosing_a_unit_in_advanced_options_selects_its_model(gui, usb, s16_unit):
    usb.devices.append(s16_unit)
    gui.w.refresh()
    gui.idle()
    gui.w.action("Advanced options...").trigger()
    gui.idle()
    adv = gui.w.advanced
    adv.choice.setCurrentIndex(next(i for i in range(adv.choice.count()) if "S16" in adv.choice.itemText(i)))
    adv._select()
    gui.idle()
    gui.w.open_home()
    gui.idle()
    assert gui.w.home.model.currentText() == "Behringer S16" and gui.w.home.go.isEnabled()
