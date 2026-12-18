"""Controls and layout primitives shared by the pages. Sizes and colours come from theme."""
from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import theme


def label(text="", role: str | None = None, wrap=True, selectable=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(wrap)
    if role:
        w.setProperty("role", role)
    if selectable:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        w.setContextMenuPolicy(Qt.DefaultContextMenu)
    return w


def mono_font(size: int | None = None) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPixelSize(size or theme.FONT_SMALL)
    return f


def mono(text="", selectable=True, wrap=False) -> QLabel:
    """Versions, identifiers, hashes: fixed width, selectable, on one line unless asked."""
    w = label(text, wrap=wrap, selectable=selectable)
    w.setFont(mono_font(theme.FONT))
    return w


def hint(w: QWidget, text: str) -> QWidget:
    """Explanation on hover. Rich text, because Qt does not wrap plain tooltips."""
    w.setToolTip("<p>" + escape(text).replace("\n", "<br>") + "</p>" if text else "")
    w.setAccessibleDescription(text)
    return w


def button(text: str, slot=None, role: str | None = None, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setAutoDefault(True)
    if role:
        b.setProperty("role", role)
    if slot:
        b.clicked.connect(lambda: slot())
    if tip:
        hint(b, tip)
    return b


def row(*items, spacing=theme.S2) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for i in items:
        if i is None:
            lay.addStretch(1)
        elif isinstance(i, QWidget):
            lay.addWidget(i)
        else:
            lay.addLayout(i)
    return lay


def clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if w := item.widget():
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear(item.layout())


def section(title: str | None = None, spacing=theme.S2) -> tuple[QWidget, QVBoxLayout]:
    """A functional group without a frame: a title, then its content."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    if title:
        lay.addWidget(label(title, "section"))
    return w, lay


def page_layout(page: QWidget) -> QVBoxLayout:
    page.setObjectName("page")
    lay = QVBoxLayout(page)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    return lay


def content(spacing=theme.S4) -> tuple[QWidget, QVBoxLayout]:
    """Page body inside the page margins."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(theme.MARGIN, theme.S3, theme.MARGIN, theme.S3)
    lay.setSpacing(spacing)
    return w, lay


def scroll(spacing=theme.S4) -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFocusPolicy(Qt.NoFocus)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    area.setWidget(inner)
    return area, lay


def line() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    f.setFixedHeight(theme.BORDER)
    return f


def set_role(w: QWidget, role: str) -> None:
    if w.property("role") != role:
        w.setProperty("role", role)
        w.style().unpolish(w)
        w.style().polish(w)


class StatusMark(QWidget):
    """Small indicator. Shape and colour both carry the state; a word always goes with it.

    ok: filled circle · warning: triangle · blocked: square · checking: half ring · pending, neutral: ring."""

    def __init__(self, status="pending", size=theme.MARK):
        super().__init__()
        self._status, self._size = status, size
        self.setFixedSize(size, size)

    def set(self, status: str) -> None:
        self._status = status
        self.setAccessibleName(theme.STATUS_WORD.get(status, ""))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, colour = float(self._size), QColor(theme.STATUS[self._status])
        if self._status in ("pending", "neutral", "checking"):
            p.setPen(QPen(colour, 1.4))
            p.setBrush(Qt.NoBrush)
            r = QRectF(1, 1, s - 2, s - 2)
            p.drawEllipse(r)
            if self._status == "checking":
                p.setPen(Qt.NoPen)
                p.setBrush(colour)
                p.drawPie(r, 90 * 16, 180 * 16)
            return
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        if self._status == "ok":
            p.drawEllipse(QRectF(0.5, 0.5, s - 1, s - 1))
        elif self._status == "warning":
            p.drawPolygon(QPolygonF([QPointF(s / 2, 0.5), QPointF(s - 0.5, s - 1), QPointF(0.5, s - 1)]))
        else:
            p.drawRect(QRectF(1, 1, s - 2, s - 2))


class StatusRow(QWidget):
    """One line of a technical status list: indicator, name, state word, then an optional explanation below."""

    NAME_WIDTH = 168

    def __init__(self, name_width: int | None = NAME_WIDTH):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.S2)
        grid.setVerticalSpacing(0)
        self.mark, self.title, self.state = StatusMark(), label(wrap=name_width is None), label(wrap=False)
        self.detail = label("", "secondary", selectable=True)
        if name_width:
            self.title.setMinimumWidth(name_width)
        grid.addWidget(self.mark, 0, 0, Qt.AlignVCenter)
        grid.addWidget(self.title, 0, 1)
        grid.addWidget(self.state, 0, 2)
        grid.addWidget(self.detail, 1, 1, 1, 2)
        grid.setColumnStretch(2 if name_width else 1, 1)
        self.detail.hide()

    def set(self, title: str, status: str, detail: str = "", more: str = "", word: str | None = None) -> None:
        """`detail` is visible below the name; `more` is on hover."""
        hint(self, more)
        self.mark.set(status)
        self.title.setText(title)
        self.state.setText(theme.STATUS_WORD.get(status, "") if word is None else word)
        set_role(self.state, status)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))
        self.setAccessibleName(f"{title}: {self.state.text()}")


CheckLine = StatusRow


class ElidedLabel(QLabel):
    """One line that never changes the layout: long text is shortened, the whole text is on hover."""

    def __init__(self, role: str | None = None):
        super().__init__()
        self._full = ""
        if role:
            self.setProperty("role", role)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def set(self, text: str, role: str | None = None) -> None:
        self._full = text
        if role:
            set_role(self, role)
        self.setToolTip(text if text else "")
        self.setAccessibleName(text)
        self._elide()

    def text_full(self) -> str:
        return self._full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(self.width(), 40)))


class ActionBar(QWidget):
    """Bottom of every page, at the same place: state of the page, progress when measurable, secondary actions,
    then the primary action at the right edge."""

    def __init__(self):
        super().__init__()
        self.setObjectName("actionbar")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(line())
        bar = QHBoxLayout()
        bar.setContentsMargins(theme.MARGIN, theme.S3 - 1, theme.MARGIN, theme.S3)
        bar.setSpacing(theme.S2)
        self.status = ElidedLabel("muted")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(160)
        self.progress.setAccessibleName("Progress")
        self.progress.hide()
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(theme.S2)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.progress)
        bar.addLayout(self.buttons)
        outer.addLayout(bar)
        self.setFixedHeight(theme.ACTION_BAR)

    def say(self, text: str, role: str = "muted") -> None:
        self.status.set(text, role)

    def add(self, *buttons: QPushButton) -> None:
        for b in buttons:
            self.buttons.addWidget(b)

    def clear(self) -> None:
        clear(self.buttons)


class Facts(QWidget):
    """Aligned name / value pairs; values are selectable. A value given as ("mono", text) is technical."""

    def __init__(self, selectable=True, key_width: int | None = None):
        super().__init__()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(theme.S4)
        self._grid.setVerticalSpacing(theme.S1)
        self._grid.setColumnStretch(1, 1)
        if key_width:
            self._grid.setColumnMinimumWidth(0, key_width)
        self._selectable = selectable
        self._shown = None

    def set(self, pairs: list[tuple[str, object]]) -> None:
        if pairs == self._shown:
            return
        self._shown = list(pairs)
        clear(self._grid)
        for r, (k, v) in enumerate(pairs):
            name = label(k, "key", wrap=False)
            if isinstance(v, tuple):
                kind, text = v
                value = mono(text, self._selectable, wrap=True) if kind == "mono" else label(text, kind, selectable=self._selectable)
            else:
                value = label(v, selectable=self._selectable)
            value.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self._grid.addWidget(name, r, 0, Qt.AlignTop)
            self._grid.addWidget(value, r, 1)


class PortLed(QWidget):
    """Port LED blinking with the stagebox's own pattern, so the technician can compare. Pattern: (colour, ms)..."""
    PATTERNS = {
        "green": [("g", 1750), ("r", 250)],
        "no-link": [("r", 250), ("-", 250)],
        "reserved": [("r", 250), ("-", 250)] * 3 + [("-", 1000)],
    }

    def __init__(self, pattern: str):
        super().__init__()
        self._steps, self._i = self.PATTERNS[pattern], 0
        self.setFixedSize(14, 14)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._next)
        self._timer.start(self._steps[0][1])

    def _next(self):
        self._i = (self._i + 1) % len(self._steps)
        self._timer.start(self._steps[self._i][1])
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.LINE), 1.4))
        p.setBrush(QColor({"g": theme.GREEN, "r": theme.RED, "-": theme.SURFACE}[self._steps[self._i][0]]))
        p.drawEllipse(QRectF(1.5, 1.5, 11, 11))


class Confirmation(QWidget):
    """Check box whose text wraps. QCheckBox alone cuts long sentences."""

    def __init__(self, text: str, changed):
        super().__init__()
        self.box = QCheckBox()
        self.box.setAccessibleName(text)
        self.box.toggled.connect(lambda _: changed())
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.S2)
        lay.addWidget(self.box, 0, Qt.AlignTop)
        t = label(text)
        t.setContentsMargins(0, 3, 0, 3)
        lay.addWidget(t, 1)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.box.toggle()


class StageboxPicture(QWidget):
    """Front panel of the SD8, AES50 struck out and tagged "SoundGrid", as the LV1 panel draws it. Identifies the
    model at a glance; dimmed while no stagebox is connected."""

    WIDTH = 224

    def __init__(self, picture: Path):
        super().__init__()
        self._on = False
        self._pixmap = QPixmap(str(picture))
        ratio = self._pixmap.height() / self._pixmap.width() if not self._pixmap.isNull() else 0.3
        self.setFixedSize(self.WIDTH, round(self.WIDTH * ratio))
        self.setAccessibleName("Behringer SD8 front panel, AES50 tagged SoundGrid")

    def sizeHint(self) -> QSize:
        return self.size()

    def set(self, connected: bool) -> None:
        self._on = connected
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(1.0 if self._on else 0.4)
        p.drawPixmap(self.rect(), self._pixmap)
