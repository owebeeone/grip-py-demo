"""The objects one File Compare window shares between its view and native code."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from grip_core import GripContext

from grip_file_compare_demo.model import FileCompareRuntime, PaneActions, Side
from .native import CompareSurface, open_document, save_document

APPLICATION_NAME = "File Compare"


class CompareApp:
    """Bind a :class:`FileCompareRuntime` to the native surface of one window."""

    def __init__(self, runtime: FileCompareRuntime) -> None:
        self.runtime = runtime
        self.on_close: Callable[[], None] | None = None
        self.surface = CompareSurface(
            on_select=runtime.select_change, on_undo_available=runtime.set_undo_available,
        )
        # The runtime retains its pane contexts, so these lookups return the same objects.
        self._pane_contexts: dict[Side, GripContext] = {
            side: runtime.context.get_or_create_child_context(side) for side in ("left", "right")
        }
        for side in ("left", "right"):
            runtime.set_pane_actions(side, PaneActions(
                open_file=partial(open_document, runtime, side),
                save=partial(save_document, runtime, side),
                save_as=partial(save_document, runtime, side, choose_path=True),
                undo=partial(self.surface.undo, side),
            ))

    def pane_context(self, side: Side) -> GripContext:
        return self._pane_contexts[side]

    def window_unmounted(self, _window: object) -> None:
        if self.on_close is not None:
            self.on_close()

    def close(self) -> None:
        self.surface.close()
