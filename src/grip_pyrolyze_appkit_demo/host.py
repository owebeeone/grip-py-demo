"""Mount the Grip demo in an AppKit window."""

from __future__ import annotations

from collections import ChainMap
from collections.abc import Callable
from datetime import datetime
from threading import get_ident, main_thread
import sys
import weakref

import pyrolyze  # noqa: F401  - installs the compiler hook before #@pyrolyze imports

import AppKit
from Foundation import NSNotificationCenter, NSObject
from PyObjCTools import AppHelper

from grip_pyrolyze import install_grip_session
from grip_pyrolyze_demo.panel_host import enable_panel_mounts
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import TabName
from pyrolyze.backends.model import TypeRef
from pyrolyze.backends.mountable_engine import MountableEngine
from pyrolyze.backends.windows import make_window_specs
from pyrolyze.runtime import AppContextStore
from pyrolyze_appkit.generated_library import AppKitUiLibrary
from pyrolyze_appkit.managed_window import ManagedAppKitWindow
from pyrolyze_appkit.native_host import AppKitRoot, mount_root

from .inspection import InspectorServices
from .ui import WINDOW_TITLE, grip_pyrolyze_appkit_demo_app

APPLICATION_NAME = "Grip PyRolyze AppKit Demo"
CONTENT_RECT = ((0.0, 0.0), (1120.0, 760.0))
MINIMUM_SIZE = (900.0, 620.0)
TICK_SECONDS = 1.0

Post = Callable[[Callable[[], None]], object]


# Objective-C class names are process-global, so they carry the package name.
class GripPyrolyzeAppKitDemoWindowDelegate(NSObject):
    """Window close and the Quit menu item end the demo; the host owns teardown."""

    def windowWillClose_(self, _notification):
        owner = self.owner()
        if owner is not None:
            owner._window_closing()

    def quitDemo_(self, _sender):
        owner = self.owner()
        if owner is not None:
            owner.request_quit()


class AppKitDemoHost:
    """One demo window: the shared runtime, the mounted UI, ticking and teardown.

    The native host dispatches Grip updates to the main thread.
    ``on_quit`` runs once when the user closes the window or chooses Quit.
    """

    def __init__(
        self,
        *,
        mock: bool = False,
        initial_tab: TabName = "overview",
        initial_time: datetime | None = None,
        post: Post | None = None,
        on_quit: Callable[[], None] | None = None,
        content_rect=CONTENT_RECT,
    ) -> None:
        if get_ident() != main_thread().ident:
            raise RuntimeError("the AppKit demo must be created on the main thread")
        self._on_quit = on_quit
        self.errors: list[BaseException] = []
        self.closed = False
        self._ticking = False
        self.runtime = DemoRuntime(initial_time=initial_time)
        try:
            if mock:
                self.runtime.set_weather_provider("mock")
            self.services = InspectorServices(self.runtime)
            runtime = self.runtime

            def configure_store(store: AppContextStore) -> None:
                install_grip_session(store, runtime.grok, main_presentation_context=runtime.main_context)
                # AppKit exposes the widget catalog here, before the host is returned.
                content_type = TypeRef("AppKit.NSView", AppKit.NSView)
                windows = make_window_specs(ManagedAppKitWindow, content_type)
                enable_panel_mounts(store, MountableEngine(ChainMap(windows, AppKitUiLibrary.WIDGET_SPECS)))

            self.root: AppKitRoot = mount_root(
                grip_pyrolyze_appkit_demo_app, runtime, self.services, content_rect[1], MINIMUM_SIZE,
                post=post,
                content_rect=content_rect,
                title=WINDOW_TITLE,
                report_error=self._report,
                configure_store=configure_store,
            )
        except BaseException:
            self.runtime.close()
            raise
        self._window = self.root.host.window
        self._delegate = GripPyrolyzeAppKitDemoWindowDelegate.alloc().init()
        self._delegate.owner = weakref.ref(self)
        # The managed window owns its delegate, including child-window teardown.
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self._delegate, "windowWillClose:", AppKit.NSWindowWillCloseNotification, self._window,
        )
        if initial_tab != "overview":
            self.runtime.set_tab(initial_tab)

    @property
    def window(self) -> object:
        return self._window

    @property
    def view(self) -> object | None:
        return self.root.view

    def _report(self, error: BaseException) -> None:
        self.errors.append(error)
        print(f"AppKit demo error: {error!r}", file=sys.stderr)

    def show(self) -> None:
        self.window.center()
        self.root.show()

    def start_ticking(self) -> None:
        """Advance the clock and poll weather once a second, as the Qt QTimer does."""
        if self._ticking:
            return
        self._ticking = True
        owner = weakref.ref(self)

        def tick() -> None:
            host = owner()
            if host is None or host.closed:
                return
            try:
                host.runtime.tick()
            except Exception as error:
                host._report(error)
            AppHelper.callLater(TICK_SECONDS, tick)

        AppHelper.callLater(TICK_SECONDS, tick)

    def install_menu(self) -> None:
        app = AppKit.NSApplication.sharedApplication()
        menu = AppKit.NSMenu.alloc().initWithTitle_(APPLICATION_NAME)
        application_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            APPLICATION_NAME, None, "",
        )
        application_menu = AppKit.NSMenu.alloc().initWithTitle_(APPLICATION_NAME)
        quit_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            f"Quit {APPLICATION_NAME}", "quitDemo:", "q",
        )
        quit_item.setTarget_(self._delegate)
        application_menu.addItem_(quit_item)
        application_item.setSubmenu_(application_menu)
        menu.addItem_(application_item)
        app.setMainMenu_(menu)

    def request_quit(self) -> None:
        on_quit, self._on_quit = self._on_quit, None
        if on_quit is not None:
            on_quit()

    def _window_closing(self) -> None:
        # Teardown closes the window itself, so it runs after this notification.
        if self.closed:
            return
        owner = weakref.ref(self)

        def finish() -> None:
            host = owner()
            if host is not None:
                host.close()
                host.request_quit()

        AppHelper.callAfter(finish)

    def close(self) -> None:
        """Unmount the UI, close the window and the runtime; safe to call twice."""
        if self.closed:
            return
        self.closed = True
        try:
            NSNotificationCenter.defaultCenter().removeObserver_(self._delegate)
            self.root.close()
        finally:
            self.runtime.close()
