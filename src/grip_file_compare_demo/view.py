#@pyrolyze
# Inspired by the two-way file view in Meld Qt.
# https://github.com/Alexander-r/meld-qt
"""Bind the comparison GRIP to the Qt window and editors."""

from grip_pyrolyze import use_grip
from pyrolyze.api import pyrolyze, use_effect, use_state
from pyrolyze.windows import Window, WindowRoot
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .controls import comparison_controls, confirm_discard, file_toolbar
from .controls import install_file_actions as install_file_actions
from .model import COMPARISON, FileCompareRuntime, Side
from .widgets import compare_editors

WINDOW_WIDTH = 920
WINDOW_HEIGHT = 500


@pyrolyze
def comparison_content(runtime: FileCompareRuntime) -> None:
    comparison = use_grip(COMPARISON)

    def edit(event: tuple[Side, int, str]) -> None:
        runtime.edit(*event)

    comparison_controls(runtime, comparison)
    compare_editors(comparison, edit, runtime.select_change, runtime.set_undo_available)


@pyrolyze
def file_compare(runtime: FileCompareRuntime) -> None:
    window_open, set_window_open = use_state(True)
    close_requested, set_close_requested = use_state(False)

    def confirm_close() -> None:
        if close_requested:
            if confirm_discard(runtime, ("left", "right")):
                set_window_open(False)
            set_close_requested(False)

    use_effect(confirm_close, deps=(close_requested,))

    with WindowRoot():
        if window_open:
            with Window(
                "File Compare", width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
                on_close_requested=lambda: set_close_requested(True),
                on_mount=lambda widget: widget.setMinimumSize(WINDOW_WIDTH, WINDOW_HEIGHT),
            ):
                with UI.CQWidget():
                    with UI.CQVBoxLayout(spacing=8):
                        file_toolbar()
                        comparison_content(runtime)
