"""Run the Night Sky Planner, a native AppKit PyRolyze showcase."""

from __future__ import annotations

from argparse import ArgumentParser
from collections.abc import Callable
import sys

import pyrolyze  # noqa: F401  (installs the compiler hook for the #@pyrolyze ui module)

from .services import PlannerServices

WINDOW_RECT = ((0, 0), (1240, 720))


def build_root(services: PlannerServices, *, post: Callable | None = None,
               report_error: Callable[[BaseException], None] | None = None):
    """Mount the planner in a new native window; the caller shows and closes it."""
    from pyrolyze_appkit.native_host import mount_root

    from .ui import observatory

    return mount_root(observatory, services, post=post, report_error=report_error,
                      content_rect=WINDOW_RECT, title='Night Sky Planner')


def _night_appearance(root_ref: list, enabled: bool) -> None:
    import AppKit

    if not root_ref:
        return
    name = AppKit.NSAppearanceNameDarkAqua if enabled else None
    root_ref[0].host.window.setAppearance_(None if name is None else AppKit.NSAppearance.appearanceNamed_(name))


def _choose_folder(current: str) -> str | None:
    import AppKit
    from Foundation import NSURL

    panel = AppKit.NSOpenPanel.openPanel()
    panel.setCanChooseDirectories_(True)
    panel.setCanChooseFiles_(False)
    panel.setCanCreateDirectories_(True)
    panel.setPrompt_('Use Folder')
    panel.setDirectoryURL_(NSURL.fileURLWithPath_(current))
    if panel.runModal() != AppKit.NSModalResponseOK:
        return None
    return str(panel.URL().path())


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--smoke-seconds', type=float, default=None,
                        help='quit automatically after this many seconds (for automated checks)')
    args = parser.parse_args(argv)
    if sys.platform != 'darwin':
        parser.error('the Night Sky Planner needs macOS (AppKit)')

    from AppKit import NSApplication, NSApplicationActivationPolicyRegular
    from Foundation import NSObject
    from PyObjCTools import AppHelper

    class WindowDelegate(NSObject):
        def windowWillClose_(self, _notification):
            AppHelper.stopEventLoop()

    app = NSApplication.sharedApplication()
    root_ref: list = []
    services = PlannerServices(on_night_mode=lambda enabled: _night_appearance(root_ref, enabled),
                               choose_folder=_choose_folder)
    root = build_root(services)
    root_ref.append(root)
    delegate = WindowDelegate.alloc().init()
    root.host.window.setDelegate_(delegate)
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    root.show()
    app.activateIgnoringOtherApps_(True)
    if args.smoke_seconds is not None:
        AppHelper.callLater(args.smoke_seconds, AppHelper.stopEventLoop)
    try:
        AppHelper.runEventLoop(installInterrupt=True)
    finally:
        root.host.window.setDelegate_(None)
        root.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
