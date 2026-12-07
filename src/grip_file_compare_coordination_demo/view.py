#@pyrolyze
"""Compose the comparison with generated PyRolyze Qt widgets."""

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QSizePolicy, QSplitter
from grip_file_compare_demo.controls import comparison_controls, file_toolbar
from grip_file_compare_demo.model import COMPARISON as FILE_COMPARISON
from grip_file_compare_demo.model import FileCompareRuntime
from grip_pyrolyze import push_grip_context, use_grip
from pyrolyze.api import MISSING, pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .model import COMPARISON, GUTTER_PORT, PANE_PORT, PANE_STATE
from .qt_ports import GUTTER_WIDTH, gutter_pixmap


def _stretch_editors(splitter: QSplitter) -> None:
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(2, 1)


@pyrolyze
def editor() -> None:
    pane = use_grip(PANE_STATE)
    port = use_grip(PANE_PORT)
    # MISSING skips the generated text constructor argument. The native editor
    # owns its text and undo history after the mount callback seeds it once.
    UI.CQPlainTextEdit(
        MISSING, objectName=f"coordination:{pane.side}:editor", minimumWidth=160,
        accessibleName=f"{pane.side.title()} file editor",
        frameShape=QFrame.Shape.NoFrame, lineWrapMode=QPlainTextEdit.LineWrapMode.NoWrap,
        on_mount=port.mount, on_unmount=port.unmount,
        on_textChanged=port.edited, on_undoAvailable=port.undo_available,
    )


@pyrolyze
def gutter() -> None:
    comparison = use_grip(COMPARISON)
    port = use_grip(GUTTER_PORT)
    UI.CQLabel(
        "", objectName="coordination:gutter", minimumWidth=GUTTER_WIDTH, maximumWidth=GUTTER_WIDTH,
        size_policy_vertical=QSizePolicy.Policy.Ignored,
        alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
        pixmap=gutter_pixmap(comparison), on_mount=port.mount, on_unmount=port.unmount,
    )


@pyrolyze
def comparison_toolbar(runtime: FileCompareRuntime) -> None:
    comparison = use_grip(FILE_COMPARISON)
    comparison_controls(runtime, comparison)


@pyrolyze
def comparison_window(runtime: FileCompareRuntime, close_guard: QObject) -> None:
    with UI.CQMainWindow(
        windowTitle="File Compare Coordination", minimumWidth=920, minimumHeight=500,
        on_mount=lambda window: window.installEventFilter(close_guard),
        on_unmount=lambda window: window.removeEventFilter(close_guard),
    ):
        with UI.CQWidget():
            with UI.CQVBoxLayout(spacing=8):
                file_toolbar()
                comparison_toolbar(runtime)
                with UI.CQSplitter(
                    Qt.Orientation.Horizontal, objectName="coordination:splitter", handleWidth=0,
                    childrenCollapsible=False, on_mount=_stretch_editors,
                ):
                    push_grip_context("left", editor)
                    gutter()
                    push_grip_context("right", editor)
