"""Run the GRIP + PyRolyze desktop demo with the native AppKit backend."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import sys

import pyrolyze  # noqa: F401  - installs the compiler hook before #@pyrolyze imports

from Foundation import NSBundle, NSProcessInfo
from PyObjCTools import AppHelper
import AppKit

from .host import APPLICATION_NAME, AppKitDemoHost
from .ui import TABS


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mock", action="store_true",
                        help="start with the deterministic offline weather provider")
    parser.add_argument("--tab", choices=TABS, default="overview", help="the page to open first")
    parser.add_argument("--smoke-seconds", type=float, default=None, metavar="N",
                        help="quit automatically after N seconds (for automated checks)")
    return parser.parse_args(argv)


def _set_application_identity() -> None:
    # Before NSApplication or background workers exist, so the menu bar uses it.
    NSProcessInfo.processInfo().setProcessName_(APPLICATION_NAME)
    info = NSBundle.mainBundle().infoDictionary()
    if info is not None:
        info["CFBundleName"] = APPLICATION_NAME
        info["CFBundleDisplayName"] = APPLICATION_NAME


def _stop_event_loop() -> None:
    """Make ``AppHelper.runEventLoop`` return instead of terminating the process.

    ``AppHelper.stopEventLoop`` ends in ``NSApp().terminate_``, which exits the
    process from inside the run loop, so ``main``'s teardown and exit status would
    never run. ``NSApplication.stop_`` only takes effect after the next event, so
    a dummy application-defined event is posted to wake the loop.
    """
    app = AppKit.NSApplication.sharedApplication()
    app.stop_(None)
    event = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        AppKit.NSEventTypeApplicationDefined, (0.0, 0.0), 0, 0.0, 0, None, 0, 0, 0,
    )
    app.postEvent_atStart_(event, False)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    _set_application_identity()
    app = AppKit.NSApplication.sharedApplication()
    host = AppKitDemoHost(mock=args.mock, initial_tab=args.tab, on_quit=_stop_event_loop)
    try:
        host.install_menu()
        app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
        host.show()
        app.activateIgnoringOtherApps_(True)
        host.start_ticking()
        if args.smoke_seconds is not None:
            AppHelper.callLater(args.smoke_seconds, host.request_quit)
        # The application already exists, so runEventLoop calls NSApp().run() and
        # returns once _stop_event_loop stops it; teardown below then always runs.
        AppHelper.runEventLoop(installInterrupt=True)
    finally:
        host.close()
    if host.errors:
        print(f"{len(host.errors)} UI error(s) were reported", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
