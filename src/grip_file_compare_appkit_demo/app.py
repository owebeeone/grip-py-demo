"""The objects one File Compare window shares between its view and native code."""

from __future__ import annotations

from functools import partial

from grip_core import GripContext

from grip_file_compare_demo.model import FileCompareRuntime, PaneActions, Side
from .native import CompareSurface, open_document, save_document


class CompareApp:
    """Bind a :class:`FileCompareRuntime` to the native surface of one window."""

    def __init__(self, runtime: FileCompareRuntime) -> None:
        self.runtime = runtime
        # Set by the launcher: the window delegate, which the window holds weakly.
        self.window_delegate = None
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

    def close(self) -> None:
        self.surface.close()
