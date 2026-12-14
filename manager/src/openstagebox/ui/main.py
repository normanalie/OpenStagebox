"""Main window."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget

from .. import APP_NAME, __version__
from ..core.errors import ManagerError
from ..diagnostics import log as logs
from ..operations.driver import lv1_compatibility
from ..operations.services import Services
from ..platform.paths import DataPaths, resource_root, user_guide
from . import theme
from .advanced import AdvancedPage
from .home import HomePage
from .operation import OperationPage
from .widgets import button, label, row
from .worker import Worker

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, services: Services, log_file, poll=True):
        super().__init__()
        self.s = services
        self.worker = Worker()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setMinimumSize(420, 480)
        screen = QApplication.primaryScreen()
        self.resize(480, min(620, screen.availableGeometry().height() - 60 if screen else 620))
        root = QWidget()
        root.setObjectName("page")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.pages = QStackedWidget()
        self.home = HomePage(services, self.worker)
        self.operation = OperationPage(services, self.worker)
        self.advanced = AdvancedPage(services, self.worker, log_file)
        self.manual = self._manual()
        for p in (self.home, self.operation, self.advanced, self.manual):
            self.pages.addWidget(p)
        lay.addWidget(self.pages, 1)
        self.notice = label("", "muted")
        self.notice.setContentsMargins(20, 0, 20, 10)
        self.notice.hide()
        lay.addWidget(self.notice)
        self.footer = QWidget()
        fl = row(None, button("Advanced options", self.open_advanced, "link"), label("·", "muted", wrap=False),
                 button("Diagnostics", self.open_diagnostics, "link"), label("·", "muted", wrap=False),
                 button("Documentation", self.open_manual, "link"), None, spacing=2)
        fl.setContentsMargins(0, 4, 0, 8)
        self.footer.setLayout(fl)
        lay.addWidget(self.footer)
        self.pages.currentChanged.connect(lambda _: self.footer.setVisible(self.pages.currentWidget() is self.home))
        self._hide_notice = QTimer(self, singleShot=True, interval=9000)
        self._hide_notice.timeout.connect(self.notice.hide)

        self.home.start.connect(self.open_operation)
        self.home.lv1_folder.connect(self._set_lv1_folder)
        self.operation.finished.connect(self.open_home)
        self.operation.diagnostics.connect(self.advanced.export)
        self.home.choose_device.connect(self.open_advanced)
        self.advanced.closed.connect(self.open_home)
        self.advanced.rescan.connect(self.refresh)
        self.advanced.message.connect(self.tell)
        QShortcut(QKeySequence("F5"), self, self.refresh)
        QShortcut(QKeySequence("Esc"), self, self._escape)
        self._timer = QTimer(self, interval=2500)
        self._timer.timeout.connect(self._poll)
        if poll:
            self._timer.start()
        self.refresh()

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
        return (lv1, self.s.driver.status(lv1), self.s.locator.running(self.s.driver.package.blocking_processes), problem)

    def _devices(self, devices, error) -> None:
        self.home.show_devices(devices, error)
        self.advanced.show_devices(devices, error)

    def _lv1(self, info, error) -> None:
        self.operation.offer_driver = not error and not info[3] and info[1].state != "current"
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
        self.home.forget()
        self.pages.setCurrentWidget(self.home)
        self.refresh()

    def _manual(self) -> QWidget:
        """The user guide, embedded: it must open without a network."""
        page = QWidget()
        page.setObjectName("page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 18, 20, 10)
        text = QTextBrowser()
        text.setOpenLinks(False)
        text.document().setDocumentMargin(14)
        text.setMarkdown(user_guide().read_text("utf-8"))
        lay.addWidget(text, 1)
        lay.addWidget(button("Back", self.open_home, "link"), 0, Qt.AlignHCenter)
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
        self.notice.setText(text)
        self.notice.show()
        self._hide_notice.start()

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
