"""Report when a native text field finishes editing.

The catalog's ``text`` kind reports every keystroke through ``on_edit`` but has
no end-of-editing event. The Qt and Tk demos commit a draft (normalise the
count, show the upper-cased description) when editing ends, so this module
observes ``NSControlTextDidEndEditingNotification`` for one field from its
``on_mount`` handler and stops observing from ``on_unmount``.
"""

from __future__ import annotations

from collections.abc import Callable

import AppKit
from Foundation import NSNotificationCenter, NSObject
import objc


# Objective-C class names are process-global, so they carry the package name.
class GripPyrolyzeAppKitDemoEndEditingObserver(NSObject):
    def initWithCallback_(self, callback):
        self = objc.super(GripPyrolyzeAppKitDemoEndEditingObserver, self).init()
        if self is None:
            return None
        self.callback = callback
        return self

    def editingEnded_(self, _notification):
        callback = self.callback
        if callback is not None:
            callback()


_OBSERVERS: dict[int, GripPyrolyzeAppKitDemoEndEditingObserver] = {}


def finish_editing_handlers(
    finish: Callable[[], None],
) -> tuple[Callable[[object], None], Callable[[object], None]]:
    """Return ``(on_mount, on_unmount)`` handlers that call ``finish`` when editing ends.

    ``on_mount`` runs once per native field, so ``finish`` must only close over
    stable objects such as the runtime and ``use_state`` setters.
    """

    def on_mount(field: object) -> None:
        stop_observing(field)
        observer = GripPyrolyzeAppKitDemoEndEditingObserver.alloc().initWithCallback_(finish)
        _OBSERVERS[id(field)] = observer
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            observer, "editingEnded:", AppKit.NSControlTextDidEndEditingNotification, field,
        )

    return on_mount, stop_observing


def stop_observing(field: object) -> None:
    observer = _OBSERVERS.pop(id(field), None)
    if observer is not None:
        observer.callback = None
        NSNotificationCenter.defaultCenter().removeObserver_(observer)


def observed_field_count() -> int:
    """How many fields are still observed; tests check that teardown removed them."""
    return len(_OBSERVERS)
