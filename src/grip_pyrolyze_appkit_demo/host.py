"""Mount the AppKit demo UI in a native window and feed it GRIP updates.

``mount_root`` from ``pyrolyze_appkit.native_host`` owns the window, the engine
and the render context. Its flush poster requires the main thread, but GRIP
stream providers (the coin feeds) publish from grip-core's async thread. The
host therefore installs its own poster: on the main thread it hands the flush
straight to ``AppKitRoot.post_flush``; from any other thread it first hops to
the main thread through ``ui_post`` (``AppHelper.callAfter`` by default). This
is the same arrangement the Qt demo makes with a queued signal and the Tk demo
with a drained queue.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from threading import get_ident, main_thread
import sys
import weakref

import pyrolyze  # noqa: F401  - installs the compiler hook before #@pyrolyze imports

import AppKit
from Foundation import NSObject
from PyObjCTools import AppHelper

from grip_pyrolyze import install_grip_session
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import TabName
from pyrolyze_appkit.native_host import AppKitRoot, mount_root

from .inspection import InspectorServices
from .ui import grip_pyrolyze_appkit_demo_app

APPLICATION_NAME = "Grip PyRolyze AppKit Demo"
WINDOW_TITLE = "Grip PyRolyze Demo (AppKit)"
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

    ``post`` is the AppKit boundary's poster (``AppHelper.callAfter`` when
    omitted); tests pass a synchronous poster. ``ui_post`` carries worker-thread
    notifications to the main thread. ``on_quit`` runs once when the user closes
    the window or chooses Quit; ``main`` uses it to stop the event loop.
    """

    def __init__(
        self,
        *,
        mock: bool = False,
        initial_tab: TabName = "overview",
        initial_time: datetime | None = None,
        post: Post | None = None,
        ui_post: Post | None = None,
        on_quit: Callable[[], None] | None = None,
        content_rect=CONTENT_RECT,
    ) -> None:
        if get_ident() != main_thread().ident:
            raise RuntimeError("the AppKit demo must be created on the main thread")
        self._main_ident = get_ident()
        self._ui_post = ui_post or AppHelper.callAfter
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
            self.root: AppKitRoot = mount_root(
                grip_pyrolyze_appkit_demo_app, runtime, self.services,
                post=post,
                content_rect=content_rect,
                title=WINDOW_TITLE,
                report_error=self._report,
                configure_store=lambda store: install_grip_session(
                    store, runtime.grok, main_presentation_context=runtime.main_context,
                ),
            )
        except BaseException:
            self.runtime.close()
            raise
        self.root.context.set_flush_poster(self._post_flush)
        window = self.root.host.window
        window.setContentMinSize_(MINIMUM_SIZE)
        self._delegate = GripPyrolyzeAppKitDemoWindowDelegate.alloc().init()
        self._delegate.owner = weakref.ref(self)
        window.setDelegate_(self._delegate)
        if initial_tab != "overview":
            self.runtime.set_tab(initial_tab)

    @property
    def window(self) -> object:
        return self.root.host.window

    @property
    def view(self) -> object | None:
        return self.root.view

    def _report(self, error: BaseException) -> None:
        self.errors.append(error)
        print(f"AppKit demo error: {error!r}", file=sys.stderr)

    def _post_flush(self, flush: Callable[[], None]) -> None:
        if get_ident() == self._main_ident:
            self._deliver(flush)
            return
        owner = weakref.ref(self)

        def deliver() -> None:
            host = owner()
            if host is not None:
                host._deliver(flush)

        self._ui_post(deliver)

    def _deliver(self, flush: Callable[[], None]) -> None:
        if self.closed:
            return

        def run() -> None:
            flush()
            # As in the Qt and Tk hosts: detach coin providers only after the
            # render that removed their viewers. In Transactional Mode this runs
            # before AppKitRoot publishes the committed tree to native views;
            # the viewers are already gone from the committed render tree.
            self.runtime.release_unmounted_scopes()

        self.root.post_flush(run)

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
            self.window.setDelegate_(None)
            self.root.close()
        finally:
            self.runtime.close()
