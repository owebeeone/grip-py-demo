"""Run the GRIP-backed PyRolyze file comparison demo as a native AppKit app."""

from __future__ import annotations

from argparse import ArgumentParser
from collections.abc import Callable
from pathlib import Path
import sys
import weakref

import pyrolyze  # noqa: F401  Installs the compiler hook before the authored view is imported.
import AppKit
from Foundation import NSObject
from PyObjCTools import AppHelper

from grip_file_compare_demo.model import FileCompareRuntime
from grip_pyrolyze import install_grip_session
from pyrolyze_appkit.native_host import AppKitRoot, mount_root

from . import native
from .app import CompareApp

APPLICATION_NAME = "File Compare"


class _WindowDelegate(NSObject):
    """Asks before closing a window with unsaved edits, then ends the app."""

    def windowShouldClose_(self, _sender):
        app = self.app()
        return app is None or native.confirm_discard(app.runtime, ("left", "right"))

    def windowWillClose_(self, _notification):
        on_close = getattr(self, "on_close", None)
        if on_close is not None:
            on_close()

    def quit_(self, _sender):
        window = getattr(self, "window", None)
        if window is not None:
            window.performClose_(None)


def build_app_root(
    app: CompareApp,
    *,
    post: Callable[[Callable[[], None]], None] | None = None,
    report_error: Callable[[BaseException], None] | None = None,
) -> AppKitRoot:
    """Mount the comparison in a new window. The caller shows and closes it."""
    from .view import file_compare

    runtime = app.runtime
    root = mount_root(
        file_compare,
        app,
        post=post,
        report_error=report_error,
        content_rect=((0, 0), (1100, 680)),
        title=APPLICATION_NAME,
        configure_store=lambda store: install_grip_session(
            store, runtime.grok, main_presentation_context=runtime.context,
        ),
    )
    window = root.host.window
    window.setContentMinSize_((920, 500))
    delegate = _WindowDelegate.alloc().init()
    delegate.app = weakref.ref(app)
    delegate.window = window
    window.setDelegate_(delegate)
    # The window keeps only a weak reference to its delegate.
    app.window_delegate = delegate
    return root


def _menu_item(title: str, action: str, key: str, target=None) -> AppKit.NSMenuItem:
    item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
    if target is not None:
        item.setTarget_(target)
    return item


def install_menus(delegate: _WindowDelegate) -> None:
    """An application menu with Quit and an Edit menu, so the editors get the standard shortcuts."""
    main = AppKit.NSMenu.alloc().initWithTitle_(APPLICATION_NAME)
    application = AppKit.NSMenu.alloc().initWithTitle_(APPLICATION_NAME)
    application.addItem_(_menu_item(f"Quit {APPLICATION_NAME}", "quit:", "q", delegate))
    edit = AppKit.NSMenu.alloc().initWithTitle_("Edit")
    for title, action, key in (
        ("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"),
        ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a"),
    ):
        edit.addItem_(_menu_item(title, action, key))
    for title, submenu in ((APPLICATION_NAME, application), ("Edit", edit)):
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        item.setSubmenu_(submenu)
        main.addItem_(item)
    AppKit.NSApplication.sharedApplication().setMainMenu_(main)


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="FILE", help="two files to compare")
    parser.add_argument(
        "--smoke-seconds", type=float, metavar="N",
        help="quit after N seconds without asking about unsaved edits (for automated checks)",
    )
    args = parser.parse_args(argv)
    if args.files and len(args.files) != 2:
        parser.error("provide two files or omit the paths to open the sample comparison")

    runtime = FileCompareRuntime()
    try:
        if args.files:
            try:
                runtime.load("left", args.files[0])
                runtime.load("right", args.files[1])
            except (OSError, ValueError) as error:
                parser.error(str(error))

        application = AppKit.NSApplication.sharedApplication()
        app = CompareApp(runtime)
        root = build_app_root(
            app, report_error=lambda error: print(f"File Compare update error: {error}", file=sys.stderr),
        )
        try:
            app.window_delegate.on_close = AppHelper.stopEventLoop
            install_menus(app.window_delegate)
            application.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
            root.host.window.center()
            root.show()
            application.activateIgnoringOtherApps_(True)
            if args.smoke_seconds is not None:
                AppHelper.callLater(args.smoke_seconds, AppHelper.stopEventLoop)
            AppHelper.runEventLoop(installInterrupt=True)
        finally:
            app.window_delegate.on_close = None
            root.close()
            app.close()
    finally:
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
