"""Main window."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QLabel, QMainWindow, QMenu, QMessageBox, QStackedWidget, QTextBrowser,
                               QWidget)

from .. import APP_NAME, __version__
from ..core.errors import ManagerError
from ..diagnostics import log as logs
from ..operations.driver import lv1_compatibility
from ..operations.models import MODELS
from ..operations.services import Services
from ..platform import system
from ..platform.paths import DataPaths, resource_root, user_guide
from . import theme
from .advanced import AdvancedPage
from .home import HomePage
from .operation import OperationPage
from .widgets import ActionBar, button, content, label, page_layout
from .worker import Worker

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, services: Services, log_file, poll=True):
        super().__init__()
        self.s = services
        self.worker = Worker()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setMinimumSize(600, 480)
        screen = QApplication.primaryScreen()
        self.resize(720, min(540, screen.availableGeometry().height() - 60 if screen else 540))
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.home = HomePage(services, self.worker)
        self.operation = OperationPage(services, self.worker)
        self.advanced = AdvancedPage(services, self.worker, log_file)
        self.manual = self._manual()
        for p in (self.home, self.operation, self.advanced, self.manual):
            self.pages.addWidget(p)
        self.lv1_state = QLabel("")
        self.statusBar().addPermanentWidget(self.lv1_state)
        self.statusBar().setSizeGripEnabled(False)
        self._busy = self._menus()

        self.home.start.connect(self.open_operation)
        self.home.lv1_folder.connect(self._set_lv1_folder)
        self.operation.finished.connect(self.open_home)
        self.operation.diagnostics.connect(self.advanced.export)
        self.home.choose_device.connect(self.open_advanced)
        self.home.model_changed.connect(self.refresh)
        self.advanced.closed.connect(self.open_home)
        self.advanced.rescan.connect(self.refresh)
        self.advanced.message.connect(self.tell)
        QShortcut(QKeySequence("Esc"), self, self._escape)
        self._timer = QTimer(self, interval=2500)
        self._timer.timeout.connect(self._poll)
        if poll:
            self._timer.start()
        self.refresh()

    def _menus(self) -> list[QAction]:
        """Secondary commands. Returns those that must wait while an operation runs."""
        bar = self.menuBar()

        def add(menu, text, slot, keys=None):
            a = menu.addAction(text, slot)
            a.setMenuRole(QAction.NoRole)          # macOS must not move them into its application menu
            if keys:
                a.setShortcut(QKeySequence(keys))
            return a
        file = bar.addMenu("&File")
        busy = [add(file, "Save diagnostic report...", self.advanced.export, "Ctrl+S"),
                add(file, "Open data folder", lambda: system.open_folder(self.s.paths.root))]
        file.addSeparator()
        quit_ = add(file, "Quit", self.close, QKeySequence.Quit)
        quit_.setMenuRole(QAction.QuitRole)
        device = bar.addMenu("&Device")
        busy += [add(device, "Scan again", self.refresh, "F5"),
                 add(device, "Select stagebox...", self.open_advanced)]
        tools = bar.addMenu("&Tools")
        busy += [add(tools, "Advanced options...", self.open_advanced, "Ctrl+,"),
                 add(tools, "Diagnostics...", self.open_diagnostics, "Ctrl+D"),
                 add(tools, "Verify embedded files", self.advanced.verify)]
        help_ = bar.addMenu("&Help")
        busy.append(add(help_, "User guide", self.open_manual, QKeySequence.HelpContents))
        about = add(help_, f"About {APP_NAME}", self._about)
        about.setMenuRole(QAction.AboutRole)
        return busy

    def action(self, text: str) -> QAction:
        return next(a for m in self.menuBar().findChildren(QMenu) for a in m.actions() if a.text() == text)

    def _about(self) -> None:
        QMessageBox.about(self, APP_NAME, f"{APP_NAME} {__version__}\n\nInstalls, updates and removes the OpenStagebox "
                                          "firmware and the Waves LV1 drivers.\nIndependent project, not affiliated with "
                                          "Behringer, Music Tribe or Waves Audio.")

    def operation_started(self) -> None:
        """Nothing else can start, and the window cannot be left, until the operation ends."""
        for a in self._busy:
            a.setEnabled(False)
        self.home.set_enabled(False)

    def operation_ended(self) -> None:
        for a in self._busy:
            a.setEnabled(True)
        self.home.set_enabled(True)

    # -- state -----------------------------------------------------------------------------------

    def _poll(self) -> None:
        """Keeps the home page current. Never while an operation page is open or work is queued."""
        if self.worker.idle and self.pages.currentWidget() is not self.operation:
            self.refresh()

    def refresh(self) -> None:
        if self.operation.running:
            return
        self.worker.submit(self.s.scan, self._devices)
        self.worker.submit(self._lv1_info, self._lv1)

    def _lv1_info(self):
        lv1 = self.s.locator.find()
        problem = None
        try:
            lv1_compatibility(self.s.driver.package, lv1)
        except ManagerError as e:
            problem = e
        return (lv1, self.s.driver.status(lv1), self.s.locator.running(self.s.driver.package.blocking_processes), problem,
                {d.package.name.split()[0]: d.status(lv1) for d in self.s.drivers.values()})

    def _devices(self, devices, error) -> None:
        self.home.show_devices(devices, error)
        self.advanced.show_devices(devices, error)

    def _lv1(self, info, error) -> None:
        self.operation.offer_driver = not error and not info[3] and info[1].state != "current"
        if self.s.locator.platform == "win32":
            self.lv1_state.setText("LV1 not found" if error else
                                   f"LV1 {info[0].version}   {MODELS[self.s.model].short}: {info[1].short}")
        self.home.show_lv1(info, error)
        self.advanced.show_lv1(info, error)

    def _set_lv1_folder(self, folder: str) -> None:
        self.s.locator.selected = folder
        self.s.state.set_setting("lv1_folder", folder)

        def done(info, error):
            self._lv1(info, error)
            if error or info[0].origin != "selected by the user":
                self.tell("This folder does not contain “eMotion LV1.exe”.")
        self.worker.submit(self._lv1_info, done)

    # -- navigation ------------------------------------------------------------------------------

    def open_home(self) -> None:
        self.home.show_model()
        self.home.forget()
        self.pages.setCurrentWidget(self.home)
        self.refresh()

    def _manual(self) -> QWidget:
        """The user guide, embedded: it must open without a network."""
        page = QWidget()
        outer = page_layout(page)
        body, lay = content(spacing=theme.S3)
        lay.addWidget(label("User guide", "title"))
        text = QTextBrowser()
        text.setOpenLinks(False)
        text.document().setDocumentMargin(theme.S3)
        text.setMarkdown(user_guide().read_text("utf-8"))
        lay.addWidget(text, 1)
        outer.addWidget(body, 1)
        bar = ActionBar()
        bar.say("Also in the documentation folder of the release.")
        bar.add(button("Back", self.open_home))
        outer.addWidget(bar)
        return page

    def open_manual(self) -> None:
        self.pages.setCurrentWidget(self.manual)

    def open_diagnostics(self) -> None:
        self.open_advanced()
        self.advanced.tabs.setCurrentIndex(self.advanced.tabs.count() - 1)

    def open_advanced(self) -> None:
        self.advanced.tabs.setCurrentIndex(0)
        self.pages.setCurrentWidget(self.advanced)
        self.advanced.refresh()
        self.refresh()

    def open_operation(self, operation_id: str) -> None:
        self.pages.setCurrentWidget(self.operation)
        self.operation.open(operation_id)

    def _escape(self) -> None:
        if self.pages.currentWidget() is self.operation:
            self.operation.leave()
        elif self.pages.currentWidget() is not self.home:
            self.open_home()

    def tell(self, text: str) -> None:
        self.statusBar().showMessage(text, 9000)

    def closeEvent(self, event) -> None:
        if self.operation.running:
            event.ignore()
            self.tell("The window cannot be closed while an operation is running. Closing now could leave the stagebox "
                      "without a working firmware.")
            return
        self._timer.stop()
        self.worker.stop()
        event.accept()


def create_app() -> QApplication:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    font = QFont(theme.FONT_FAMILY) if theme.FONT_FAMILY else QApplication.font()
    font.setPixelSize(theme.FONT)
    app.setFont(font)
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)          # native title bar in the same theme
    assets = resource_root() / "assets"
    app.setWindowIcon(QIcon(str(assets / "icon.png")))
    app.setStyleSheet(theme.QSS.replace("%CHECK%", (assets / "check.png").as_posix()))
    return app


def run_gui(data_dir: str | None) -> int:
    app = create_app()
    log_file = None
    try:
        paths = DataPaths.locate(data_dir)
        log_file = logs.start(paths.logs)
        services = Services(paths)
    except (ManagerError, OSError) as e:
        text = f"{e.what}\n\n{e.next_steps}" if isinstance(e, ManagerError) else \
            f"The data folder cannot be written.\n\n{e}"
        logging.exception("start-up failed")
        QMessageBox.critical(None, APP_NAME, text)
        return 1

    def crash(kind, value, trace):
        log.critical("unhandled error", exc_info=(kind, value, trace))
    sys.excepthook = crash
    window = MainWindow(services, log_file)
    window.show()
    return app.exec()
