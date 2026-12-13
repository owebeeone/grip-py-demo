"""Observe drag-out releases while Magic Tabs owns in-window moves and splits."""

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPoint, QTimer, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QTabBar, QTabWidget, QToolTip, QWidget

from pyrolyze.magic_tabs import Applied, Arrangement, Tab

from .shared import Session


@dataclass
class Press:
    bar: QTabBar
    tab: Tab
    state: Arrangement
    start: QPoint
    outside: bool = False


class TearOff(QObject):
    def __init__(self, window: QWidget, session: Session) -> None:
        super().__init__(window)
        self.window = window
        self.session = session
        self.press: Press | None = None
        self.pending: tuple[Tab, QPoint] | None = None
        QApplication.instance().installEventFilter(self)

    def close(self) -> None:
        QApplication.instance().removeEventFilter(self)
        self.cancel()

    def cancel(self) -> None:
        if self.press and self.press.outside:
            QToolTip.hideText()
        self.press = None

    def begin(self, bar: QTabBar, event: QMouseEvent) -> None:
        pane = bar.parentWidget()
        index = bar.tabAt(event.position().toPoint())
        if not isinstance(pane, QTabWidget) or index < 0 or not bar.isTabEnabled(index):
            return
        state = self.session.desk.presentation
        for region in state.regions:
            if region.id == pane.objectName() and index < len(region.tabs):
                self.press = Press(bar, region.tabs[index], state, event.globalPosition().toPoint())
                return

    @staticmethod
    def place(window: QWidget, point: QPoint) -> None:
        frame = window.frameGeometry()
        title = window.geometry().top() - frame.top()
        window.windowHandle().setFramePosition(point - QPoint(frame.width() // 2, title // 2))

    def eventFilter(self, receiver: QObject, event: QEvent) -> bool:
        kind = event.type()
        if self.pending and kind == QEvent.Type.Show and isinstance(receiver, QWidget) and receiver.isWindow():
            tab, point = self.pending
            if receiver.windowTitle() == tab.title and receiver.windowHandle().transientParent() is self.window.windowHandle():
                self.pending = None
                receiver.resize(760, 560)
                # Cocoa may add the native title bar after the Show event.
                QTimer.singleShot(0, receiver, lambda: self.place(receiver, point))
        if kind == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
            self.cancel()
            if event.button() == Qt.MouseButton.LeftButton and isinstance(receiver, QTabBar) and receiver.window() is self.window:
                self.begin(receiver, event)
        press = self.press
        if press is None:
            return False
        if (self.session.desk.presentation is not press.state
                or (isinstance(event, QKeyEvent) and event.key() == Qt.Key.Key_Escape)
                or (receiver in (press.bar, self.window) and kind in (
                    QEvent.Type.UngrabMouse, QEvent.Type.Hide, QEvent.Type.Resize, QEvent.Type.WindowDeactivate,
                ))):
            self.cancel()
            return False
        if receiver is press.bar and isinstance(event, QMouseEvent):
            point = event.globalPosition().toPoint()
            outside = not self.window.frameGeometry().contains(point)
            if kind == QEvent.Type.MouseMove:
                if not event.buttons() & Qt.MouseButton.LeftButton:
                    self.cancel()
                elif (point - press.start).manhattanLength() >= QApplication.startDragDistance():
                    if outside and not press.outside:
                        QToolTip.showText(point, f"Release to float {press.tab.title}", press.bar)
                    elif press.outside and not outside:
                        QToolTip.hideText()
                    press.outside = outside
            elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self.cancel()
                if outside and press.outside:
                    # A synchronous render can deliver Show inside detach.
                    self.pending = press.tab, point
                    if not isinstance(self.session.desk.detach(press.tab.id), Applied):
                        self.pending = None
        # Let the toolkit adapter retire its own gesture on every release.
        return False
