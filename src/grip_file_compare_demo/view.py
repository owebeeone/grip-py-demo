#@pyrolyze
# Inspired by the two-way file view in Meld Qt.
# https://github.com/Alexander-r/meld-qt
"""Bind the comparison GRIP to the custom Qt window and editors."""

from grip_pyrolyze import use_grip
from pyrolyze.api import pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .controls import comparison_controls, confirm_discard, file_toolbar
from .controls import install_file_actions as install_file_actions
from .model import COMPARISON, FileCompareRuntime, Side
from .widgets import compare_editors
from .window import comparison_window


@pyrolyze
def comparison_content(runtime: FileCompareRuntime) -> None:
    comparison = use_grip(COMPARISON)

    def edit(event: tuple[Side, int, str]) -> None:
        runtime.edit(*event)

    comparison_controls(runtime, comparison)
    compare_editors(comparison, edit, runtime.select_change, runtime.set_undo_available)


@pyrolyze
def file_compare(runtime: FileCompareRuntime) -> None:
    with comparison_window(lambda: confirm_discard(runtime, ("left", "right"))):
        with UI.CQWidget():
            with UI.CQVBoxLayout(spacing=8):
                file_toolbar()
                comparison_content(runtime)
