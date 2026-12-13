#@pyrolyze
"""AppKit Magic Tabs edition of the GRIP demo."""

from __future__ import annotations

import sys

import AppKit
from PyObjCTools import AppHelper

from grip_pyrolyze_appkit_demo import ui
from grip_pyrolyze_appkit_demo.inspection import InspectorServices
from grip_pyrolyze_appkit_demo.main import _set_application_identity, _stop_event_loop
from grip_pyrolyze_appkit_demo.stacking import fill_column, fill_row, window_column
from grip_pyrolyze_appkit_demo.ui import graph_inspector, source_inspector
from grip_pyrolyze import use_grip
from pyrolyze.api import advertise_mount, keyed, mount, mount_key, pyrolyze, slotted, use_effect, use_memo
from pyrolyze.magic_tabs import Arrangement, FloatingOutlet
from pyrolyze.windows import Window, child_windows
from pyrolyze_appkit.extensions.magic_tabs import FloatingTab, _Pane, _host_boundary
from pyrolyze_appkit.generated_library import AppKitUiLibrary as AK
from pyrolyze_appkit.native_host import mount_root

from .appkit_gesture import DemoDocking
from .shared import DemoWorkbench, Session, Page, app, page_contents


def _workspace_column(column) -> None:
    window_column(column)
    # A manually positioned dock has no arranged children to size it.
    column.setDistribution_(AppKit.NSStackViewDistributionFill)


class AppKitSession(Session):
    docking: DemoDocking | None = None

    def post(self, callback) -> None:
        def deliver() -> None:
            callback()
            if self.docking is not None:
                self.docking.restore_layout()

        AppHelper.callAfter(deliver)


@pyrolyze
def page(context: Page) -> None:
    with AK.column(spacing=12, on_mount=fill_column):
        page_contents(context)
        with mount(AK.mounts.views(stretch=1)):
            AK.view()


@pyrolyze
def graph_page(desk: DemoWorkbench) -> None:
    services = use_memo(lambda: InspectorServices(desk.runtime), deps=(desk,))
    with AK.column(spacing=8, on_mount=fill_column):
        AK.button(title="Dump Graph", on_click=services.dump_graph)
        with mount(AK.mounts.views(stretch=1)):
            graph_inspector(services)


@pyrolyze
def source_page(desk: DemoWorkbench) -> None:
    source_inspector(desk.runtime)


@pyrolyze
def surface(desk: DemoWorkbench, arrangement: Arrangement) -> None:
    state = desk.visible(arrangement)
    boundary = slotted(_host_boundary)
    docking = use_memo(lambda: DemoDocking(desk, boundary), deps=(desk, boundary))
    use_effect(lambda: docking.project(state), deps=(docking, state))
    runtime = desk.runtime
    use_effect(desk.sync_active, deps=(state.active,))
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with Window(desk.session.title, width=1340, height=840, center=True,
                on_close_requested=desk.session.on_close):
        with AK.column(spacing=10, on_mount=_workspace_column):
            with AK.row(spacing=12, on_mount=fill_row):
                AK.paragraph(value="GRIP · Magic Tabs", style="title")
                with mount(AK.mounts.views(stretch=1)):
                    AK.view()
                AK.paragraph(value=f"Sydney temp {temp if temp is not None else '–'}°C", style="headline")
            with mount(AK.mounts.views(stretch=1)):
                with AK.row(spacing=8, on_mount=docking.mount, on_unmount=docking.unmount):
                    for region in keyed(state.regions, key=lambda region: region.id):
                        with mount(AK.mounts.views()):
                            with _Pane(desk, region, boundary, docking):
                                for tab in keyed(region.tabs, key=lambda tab: tab.id):
                                    advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)
            with AK.row(spacing=10, on_mount=fill_row):
                AK.button(title="Reset tabs", on_click=desk.session.reset)
                AK.button(title=desk.float_label(state), on_click=desk.toggle_float)
                AK.paragraph(value="Drag outside the window to float a tab. Drop at a pane edge to split.", style="caption")
        with mount(child_windows):
            FloatingOutlet(desk)
            for item in keyed(state.floating, key=lambda item: item):
                with FloatingTab(desk, item):
                    advertise_mount(item.tab.mount_name, target=mount_key(item.tab.mount_name), expose=True)


def run(args) -> int:
    _set_application_identity()
    native = AppKit.NSApplication.sharedApplication()
    native.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
    menu = AppKit.NSMenu.alloc().init()
    item = menu.addItemWithTitle_action_keyEquivalent_("GRIP", None, "")
    actions = AppKit.NSMenu.alloc().init()
    actions.addItemWithTitle_action_keyEquivalent_("Quit GRIP Magic Tabs", "stop:", "q").setTarget_(native)
    item.setSubmenu_(actions)
    native.setMainMenu_(menu)
    session = AppKitSession("AppKit", ui, page, graph_page, source_page, mock=args.mock, initial=args.tab, on_close=_stop_event_loop)
    errors = []

    def report(error: BaseException) -> None:
        errors.append(error)
        print(f"Magic Tabs error: {error!r}", file=sys.stderr)

    try:
        root = mount_root(app, session, surface, configure_store=session.configure, post=session.post, report_error=report)

        def tick() -> None:
            if not root.closed:
                session.runtime.tick()
                AppHelper.callLater(1.0, tick)

        try:
            root.show()
            native.activateIgnoringOtherApps_(True)
            AppHelper.callLater(1.0, tick)
            if args.smoke_seconds is not None:
                AppHelper.callLater(args.smoke_seconds, _stop_event_loop)
            AppHelper.runEventLoop(installInterrupt=True)
        finally:
            root.close()
    finally:
        session.runtime.close()
    return int(bool(errors))
