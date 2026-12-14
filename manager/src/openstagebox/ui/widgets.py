"""Small widgets shared by the pages."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QToolTip,
                               QVBoxLayout, QWidget)

from . import theme


def label(text="", role: str | None = None, wrap=True, selectable=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(wrap)
    if role:
        w.setProperty("role", role)
    if selectable:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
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


def row(*items, spacing=8) -> QHBoxLayout:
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


def panel(*, margins=16, spacing=10) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    return f, lay


def scroll() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFocusPolicy(Qt.NoFocus)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    area.setWidget(inner)
    return area, lay


class StatusMark(QWidget):
    """Tick, exclamation mark, cross or ring: the shape carries the meaning, not only the colour."""

    def __init__(self, status="off", size=18):
        super().__init__()
        self._status, self._size = status, size
        self.setFixedSize(size, size)

    def set(self, status: str) -> None:
        self._status = status
        self.setAccessibleName({"ok": "OK", "warning": "Warning", "blocked": "Blocked"}.get(status, ""))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, colour = self._size, QColor(theme.STATUS[self._status])
        p.scale(s / 18, s / 18)
        if self._status == "off":
            p.setPen(QPen(colour, 2))
            p.drawEllipse(3, 3, 12, 12)
            return
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        p.drawEllipse(0, 0, 18, 18)
        p.setPen(QPen(QColor("#10161a"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self._status == "ok":
            p.drawPolyline([QPointF(5, 9.5), QPointF(8, 12.3), QPointF(13, 6.2)])
        elif self._status == "warning":
            p.drawLine(QPointF(9, 4.5), QPointF(9, 10))
            p.drawPoint(QPointF(9, 13.3))
        else:
            p.drawLine(QPointF(6, 6), QPointF(12, 12))
            p.drawLine(QPointF(12, 6), QPointF(6, 12))


class Info(QWidget):
    """Small “i”: says that an explanation exists. Hover, or click on a touch screen."""

    def __init__(self, text=""):
        super().__init__()
        self.setFixedSize(16, 16)
        self.set(text)

    def set(self, text: str) -> None:
        hint(self, text)
        if self.parent() or not text:              # shown alone, it would open its own window
            self.setVisible(bool(text))

    def mouseReleaseEvent(self, e):
        QToolTip.showText(e.globalPosition().toPoint(), self.toolTip(), self)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#77818d"), 1.2))
        p.drawEllipse(QRectF(1.5, 1.5, 13, 13))
        p.setPen(QPen(QColor("#77818d"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(8, 7.6), QPointF(8, 11.2))
        p.drawPoint(QPointF(8, 4.9))


def noted(text: str, more: str, role: str | None = None) -> QHBoxLayout:
    """A short visible text, the rest on hover."""
    w = label(text, role)
    if more:
        hint(w, more)
    info = Info(more)
    lay = row(w, spacing=8)
    lay.setStretch(0, 1)
    lay.addWidget(info, 0, Qt.AlignTop)
    return lay


class PortLed(QWidget):
    """Animated port LED, so the technician can compare with the stagebox. Pattern: (colour, ms)..."""
    PATTERNS = {
        "green": [("g", 1750), ("r", 250)],
        "no-link": [("r", 250), ("-", 250)],
        "reserved": [("r", 250), ("-", 250)] * 3 + [("-", 1000)],
    }

    def __init__(self, pattern: str):
        super().__init__()
        self._steps, self._i = self.PATTERNS[pattern], 0
        self.setFixedSize(22, 22)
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
        p.setPen(QPen(QColor(theme.LINE), 2))
        p.setBrush(QColor({"g": theme.GREEN, "r": "#ff4b3e", "-": theme.BG}[self._steps[self._i][0]]))
        p.drawEllipse(3, 3, 16, 16)


class Facts(QWidget):
    """Aligned name / value pairs."""

    def __init__(self, selectable=True):
        super().__init__()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(6)
        self._grid.setColumnStretch(1, 1)
        self._selectable = selectable
        self._shown = None

    def set(self, pairs: list[tuple[str, str]]) -> None:
        if pairs == self._shown:
            return
        self._shown = list(pairs)
        clear(self._grid)
        for r, (k, v) in enumerate(pairs):
            name = label(k, "muted", wrap=False)
            value = label(v, selectable=self._selectable)
            value.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self._grid.addWidget(name, r, 0, Qt.AlignTop)
            self._grid.addWidget(value, r, 1)


def _icon(p: QPainter, name: str) -> None:
    """Line drawings on a 24 x 24 grid, in the current pen."""
    if name == "chip":
        p.drawRoundedRect(5, 5, 14, 14, 2, 2)
        p.drawRect(9, 9, 6, 6)
        for k in (9, 15):
            for a, b in ((2, 5), (19, 22)):
                p.drawLine(k, a, k, b)
                p.drawLine(a, k, b, k)
    elif name == "download":
        p.drawLine(12, 3, 12, 14)
        p.drawPolyline([QPointF(7.5, 10), QPointF(12, 14.5), QPointF(16.5, 10)])
        p.drawPolyline([QPointF(3, 15), QPointF(3, 20), QPointF(21, 20), QPointF(21, 15)])
    elif name == "history":
        p.drawArc(QRectF(3, 3, 18, 18), 160 * 16, -305 * 16)
        p.drawPolyline([QPointF(3, 3.5), QPointF(3.4, 9), QPointF(8.8, 8.6)])
        p.drawPolyline([QPointF(12, 7.5), QPointF(12, 12.5), QPointF(15.5, 14.2)])
    elif name == "remove":
        p.drawPolyline([QPointF(20, 11), QPointF(20, 7.5), QPointF(12, 3), QPointF(4, 7.5), QPointF(4, 16.5),
                        QPointF(12, 21), QPointF(14.5, 19.6)])
        p.drawPolyline([QPointF(4, 7.5), QPointF(12, 12), QPointF(20, 7.5)])
        p.drawLine(12, 12, 12, 21)
        p.drawLine(16.5, 16.5, 22, 16.5)


class Confirmation(QWidget):
    """Check box whose text wraps. QCheckBox alone cuts long sentences."""

    def __init__(self, text: str, changed):
        super().__init__()
        self.box = QCheckBox()
        self.box.setAccessibleName(text)
        self.box.toggled.connect(lambda _: changed())
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.box, 0, Qt.AlignTop)
        t = label(text)
        t.setContentsMargins(0, 4, 0, 4)
        lay.addWidget(t, 1)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.box.toggle()


class OperationCard(QPushButton):
    """One selectable operation: icon, title, selection mark. The explanation is a tooltip."""

    def __init__(self, operation_id: str, icon: str, title: str, detail: str):
        super().__init__()
        self.operation_id, self._icon, self._title = operation_id, icon, title
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setAccessibleName(title)
        hint(self, detail)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self._by_keyboard = False

    def focusInEvent(self, e):
        self._by_keyboard = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(e)

    def sizeHint(self) -> QSize:
        return QSize(360, round(QFontMetricsF(self.font()).height() + 32))

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, w, h = self.isChecked(), self.width(), self.height()
        fill = theme.SELECTED if on else theme.RAISED if self.underMouse() else theme.PANEL
        edge = theme.TEXT if self.hasFocus() and self._by_keyboard else theme.ACCENT if on else theme.LINE
        p.setPen(QPen(QColor(edge), 1.2))
        p.setBrush(QColor(fill))
        p.drawRoundedRect(QRectF(0.7, 0.7, w - 1.4, h - 1.4), 8, 8)
        p.setBrush(Qt.NoBrush)
        pen = QPen(QColor(theme.ACCENT if on else theme.MUTED), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.save()
        p.translate(16, h / 2 - 12)
        p.setPen(pen)
        _icon(p, self._icon)
        p.restore()
        bold = QFont(self.font())
        bold.setWeight(QFont.DemiBold)
        bold.setPointSizeF(bold.pointSizeF() * 1.08)
        p.setFont(bold)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(54, 0, w - 54 - 44, h), Qt.AlignLeft | Qt.AlignVCenter, self._title)
        p.translate(w - 34, h / 2 - 9)
        p.setPen(QPen(QColor(theme.ACCENT if on else "#66727a"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawEllipse(1, 1, 16, 16)
        if on:
            p.drawPolyline([QPointF(5.4, 9.4), QPointF(8, 11.8), QPointF(12.6, 6.6)])


class StageboxPicture(QWidget):
    """Own line drawing of the stagebox: ports on the left, eight inputs above eight outputs."""

    def __init__(self):
        super().__init__()
        self._on = False
        self.setFixedSize(118, 72)

    def set(self, connected: bool) -> None:
        self._on = connected
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.LINE), 1))
        p.setBrush(QColor(theme.PANEL))
        p.drawRoundedRect(QRectF(0.5, 0.5, 117, 71), 10, 10)
        edge, part = QColor(theme.TEXT if self._on else "#66727a"), QColor(theme.MUTED if self._on else "#4b545e")
        p.setBrush(QColor("#0f1216"))
        p.setPen(QPen(edge, 1.3))
        p.drawRoundedRect(QRectF(13, 20, 92, 32), 2.5, 2.5)
        p.setPen(QPen(edge, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(10, 24), QPointF(10, 48))
        p.drawLine(QPointF(108, 24), QPointF(108, 48))
        p.setPen(QPen(part, 1))
        p.setBrush(Qt.NoBrush)
        for y in (27.5, 35, 42.5):
            p.drawRect(QRectF(18.5, y, 5, 4.2))
        for i in range(8):
            for y in (31, 43):
                p.drawEllipse(QPointF(32.5 + i * 9.3, y), 3.1, 3.1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.GREEN if self._on else "#4b545e"))
        p.drawEllipse(QPointF(21, 23.8), 1.3, 1.3)


class CheckLine(QWidget):
    """State of one group of checks. Text appears only when there is something to say."""

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.mark, self.title, self.detail = StatusMark(size=16), label(), label("", "muted")
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(self.title)
        text.addWidget(self.detail)
        self.info = Info()
        lay.addWidget(self.mark, 0, Qt.AlignTop)
        lay.addLayout(text, 1)
        lay.addWidget(self.info, 0, Qt.AlignTop)

    def set(self, title: str, status: str, detail: str = "", more: str = "") -> None:
        """`detail` is always visible, `more` only on hover."""
        hint(self, more)
        self.info.set(more)
        self.mark.set(status)
        self.title.setText(title)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))


def line() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    f.setFixedHeight(1)
    return f


def set_role(w: QWidget, role: str) -> None:
    if w.property("role") != role:
        w.setProperty("role", role)
        w.style().unpolish(w)
        w.style().polish(w)
