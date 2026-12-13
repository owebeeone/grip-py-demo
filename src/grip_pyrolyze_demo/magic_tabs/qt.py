#@pyrolyze
"""Qt Magic Tabs edition of the GRIP demo."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget

from grip_pyrolyze import use_grip
from pyrolyze.api import advertise_mount, keyed, mount, mount_key, pyrolyze, use_effect, use_memo
from pyrolyze.magic_tabs import Arrangement, FloatingOutlet
from pyrolyze.windows import Window, child_windows
from pyrolyze_qt6.extensions.magic_tabs import DockedTabs, FloatingTab
from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt
from pyrolyze_qt6.native_host import mount_root

from .. import ui
from ..editors import connect_editors
from ..inspection import DemoInspector
from ..ui import source_inspector
from .qt_gesture import TearOff
from .shared import DemoWorkbench, Session, Page, TabsRuntime, app, page_contents


@dataclass
class Editors:
    runtime: TabsRuntime
    widget: QWidget | None = None

    def attach(self, widget: QWidget) -> None:
        self.widget = widget
        # The parent mounts before its fields. Cancel this callback if the page moves.
        QTimer.singleShot(0, widget, lambda: connect_editors(widget, self.runtime))

    def detach(self, widget: QWidget) -> None:
        if self.widget is widget:
            self.widget = None

    def sync(self) -> None:
        if self.widget is not None:
            connect_editors(self.widget, self.runtime)


class QtSession(Session):
    gesture: TearOff | None = None

    def attach(self, window: QWidget) -> None:
        def install() -> None:
            self.gesture = TearOff(window, self)
        QTimer.singleShot(0, window, install)

    def detach(self, window: QWidget) -> None:
        if self.gesture is not None and self.gesture.window is window:
            self.gesture.close()
            self.gesture = None


@pyrolyze
def page(context: Page) -> None:
    runtime = context.runtime
    if context.name == "clock":
        editors = use_memo(lambda: Editors(runtime), deps=(runtime,))
        count = use_grip(runtime.grips.COUNT, runtime.main_context)
        text = use_grip(runtime.grips.DESCRIPTION, runtime.description_context)
        use_effect(editors.sync, deps=(count, text))
        with Qt.CQWidget(on_mount=editors.attach, on_unmount=editors.detach):
            with Qt.CQVBoxLayout():
                page_contents(context)
    else:
        with Qt.CQWidget():
            with Qt.CQVBoxLayout():
                page_contents(context)


@pyrolyze
def graph_page(desk: DemoWorkbench) -> None:
    inspector = use_memo(lambda: DemoInspector(desk.runtime), deps=(desk,))
    Qt.CQWidget(on_mount=inspector.attach_graph, on_unmount=inspector.detach_graph)


@pyrolyze
def source_page(desk: DemoWorkbench) -> None:
    source_inspector(desk.runtime)


@pyrolyze
def surface(desk: DemoWorkbench, arrangement: Arrangement) -> None:
    state = desk.visible(arrangement)
    runtime = desk.runtime
    use_effect(desk.sync_active, deps=(state.active,))
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with Window(desk.session.title, width=1340, height=840, min_width=477, center=True,
                on_mount=desk.session.attach, on_unmount=desk.session.detach):
        with Qt.CQWidget():
            with Qt.CQVBoxLayout():
                with Qt.CQHBoxLayout():
                    Qt.CQLabel("GRIP  ·  Magic Tabs", styleSheet="font-weight: bold; font-size: 18px;")
                    Qt.CQPushButton("Reset tabs", objectName="tabs:reset", on_clicked=desk.session.reset)
                    Qt.CQLabel(f"Sydney temp {temp if temp is not None else '–'}°C")
                with DockedTabs(desk, state):
                    for region in keyed(state.regions, key=lambda region: region.id):
                        for tab in keyed(region.tabs, key=lambda tab: tab.id):
                            advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)
                with Qt.CQHBoxLayout():
                    Qt.CQPushButton(desk.float_label(state), objectName="tabs:float", on_clicked=desk.toggle_float)
                    Qt.CQLabel("Drag outside the window to float a tab. Drop at a pane edge to split.", wordWrap=True)
        with mount(child_windows):
            FloatingOutlet(desk)
            for item in keyed(state.floating, key=lambda item: item):
                with FloatingTab(desk, item):
                    advertise_mount(item.tab.mount_name, target=mount_key(item.tab.mount_name), expose=True)


def run(args) -> int:
    session = QtSession("Qt", ui, page, graph_page, source_page, mock=args.mock, initial=args.tab)
    try:
        root = mount_root(app, session, surface, configure_store=session.configure)
        try:
            timer = QTimer(root.host.app)
            timer.timeout.connect(session.runtime.tick)
            timer.start(1000)
            if args.smoke_seconds is not None:
                QTimer.singleShot(round(1000 * args.smoke_seconds), root.host.app.quit)
            return root.host.exec()
        finally:
            timer.stop()
            timer.deleteLater()
            root.close()
    finally:
        session.runtime.close()
