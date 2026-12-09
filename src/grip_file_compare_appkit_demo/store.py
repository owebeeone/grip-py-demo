"""Read GRIP values from AppKit components with main-thread notifications.

``grip_pyrolyze.use_grip`` notifies on whichever thread publishes. The
comparison's async diff tap publishes from GRIP's engine loop, and the AppKit
host only accepts runtime entry on the main thread, so this reader forwards
every notification that arrives off the main thread to the main run loop.
Notifications on the main thread pass through unchanged.
"""

from __future__ import annotations

from collections.abc import Callable
from threading import get_ident, main_thread
from typing import Any, TypeVar, cast

from grip_core import Grip, GripContext
from grip_pyrolyze import use_grip
from PyObjCTools import AppHelper
from pyrolyze.api import pyrolyze_slotted
from pyrolyze.runtime import ExternalStoreRef, SlotRuntimeContext

T = TypeVar("T")

_MAIN_THREAD = main_thread().ident


@pyrolyze_slotted
def main_thread_grip(
    grip: Grip[T],
    ctx: GripContext,
    *,
    __pyrolyze_ctx: SlotRuntimeContext = cast(Any, None),
) -> ExternalStoreRef[T | None]:
    """Return ``grip`` in ``ctx`` as a store whose listeners run on the main thread.

    Use it like ``use_grip``: ``value = main_thread_grip(GRIP, ctx)`` in a component body.
    """
    ref = use_grip(grip, ctx)

    def subscribe(listener: Callable[[], None]) -> Callable[[], None]:
        active = True

        def deliver() -> None:
            if active:
                listener()

        def notify() -> None:
            if get_ident() == _MAIN_THREAD:
                deliver()
            else:
                AppHelper.callAfter(deliver)

        unsubscribe = ref.subscribe(notify)

        def cleanup() -> None:
            nonlocal active
            active = False
            unsubscribe()

        return cleanup

    return ExternalStoreRef(identity=ref.identity, subscribe=subscribe, get=ref.get)
