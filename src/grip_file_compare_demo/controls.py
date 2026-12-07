#@pyrolyze
"""File dialogs and toolbar components shared by both comparison demos."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPlainTextEdit

from grip_pyrolyze import push_grip_context, use_grip
from pyrolyze.api import pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .model import PANE_ACTIONS, PANE_CONTROLS, Comparison, FileCompareRuntime, PaneActions, Side


def confirm_discard(runtime: FileCompareRuntime, sides: tuple[Side, ...]) -> bool:
    dirty = []
    for side in sides:
        document = runtime.document(side)
        if document.dirty:
            dirty.append(document.path.name if document.path else f"{side} buffer")
    if not dirty:
        return True

    result = QMessageBox.warning(
        QApplication.activeWindow(),
        "Unsaved changes",
        f"Discard unsaved changes in {', '.join(dirty)}?",
        QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    )
    return result == QMessageBox.StandardButton.Discard


def open_document(runtime: FileCompareRuntime, side: Side) -> None:
    parent = QApplication.activeWindow()
    document = runtime.document(side)
    directory = str(document.path.parent) if document.path else ""
    filename, _ = QFileDialog.getOpenFileName(parent, f"Open {side} file", directory)
    if not filename or not confirm_discard(runtime, (side,)):
        return
    try:
        runtime.load(side, Path(filename))
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, f"Could not open {side} file", str(error))


def save_document(runtime: FileCompareRuntime, side: Side, *, choose_path: bool = False) -> None:
    parent = QApplication.activeWindow()
    document = runtime.document(side)
    path = document.path
    save_as = choose_path or path is None
    if save_as:
        initial = str(path) if path else f"{side}.txt"
        filename, _ = QFileDialog.getSaveFileName(parent, f"Save {side} file", initial)
        if not filename:
            return
        path = Path(filename)

    try:
        runtime.save(side, path, overwrite=save_as)
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, f"Could not save {side} file", str(error))


def undo_document(side: Side) -> None:
    window = QApplication.activeWindow()
    if window is None:
        return
    editor = window.findChild(QPlainTextEdit, f"compare:{side}:editor")
    if editor is not None:
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        editor.undo()


def install_file_actions(
    runtime: FileCompareRuntime, *, undo: Callable[[Side], None] = undo_document,
) -> None:
    for side in ("left", "right"):
        runtime.set_pane_actions(side, PaneActions(
            open_file=partial(open_document, runtime, side),
            save=partial(save_document, runtime, side),
            save_as=partial(save_document, runtime, side, choose_path=True),
            undo=partial(undo, side),
        ))


def change_status(comparison: Comparison) -> str:
    if comparison.error:
        return comparison.error
    if comparison.pending:
        return "Comparing…"
    if not comparison.hunks:
        return "Files match"
    if comparison.active is None:
        return f"{len(comparison.hunks)} changes"
    return f"Change {comparison.active + 1} of {len(comparison.hunks)}"


@pyrolyze
def file_controls() -> None:
    pane = use_grip(PANE_CONTROLS)
    actions = use_grip(PANE_ACTIONS)
    if pane is None or actions is None:
        return

    side = pane.side
    title = f"{side.capitalize()} · {pane.path.name if pane.path else 'Untitled'}"
    if pane.dirty:
        title += " *"

    with UI.CQHBoxLayout(spacing=6):
        UI.CQLabel(
            title, maximumWidth=230, textFormat=Qt.TextFormat.PlainText,
            toolTip=str(pane.path) if pane.path else title,
            objectName=f"compare:{side}:filename",
        )
        UI.CQPushButton(
            "Open…", accessibleName=f"Open {side} file", objectName=f"compare:{side}:open",
            on_clicked=actions.open_file,
        )
        UI.CQPushButton(
            "Save", accessibleName=f"Save {side} file", objectName=f"compare:{side}:save",
            enabled=pane.can_save,
            on_clicked=actions.save,
        )
        UI.CQPushButton(
            "Save As…", accessibleName=f"Save {side} file as", objectName=f"compare:{side}:save-as",
            on_clicked=actions.save_as,
        )
        UI.CQPushButton(
            "Undo", accessibleName=f"Undo edit in {side} pane", objectName=f"compare:{side}:undo",
            enabled=pane.can_undo,
            on_clicked=actions.undo,
        )


@pyrolyze
def comparison_controls(runtime: FileCompareRuntime, comparison: Comparison) -> None:
    can_navigate = bool(comparison.hunks) and not comparison.pending
    can_copy = can_navigate and comparison.active is not None

    with UI.CQHBoxLayout(spacing=8):
        UI.CQPushButton(
            "Previous change", enabled=can_navigate, objectName="compare:previous",
            on_clicked=runtime.previous_change,
        )
        UI.CQPushButton(
            "Next change", enabled=can_navigate, objectName="compare:next",
            on_clicked=runtime.next_change,
        )
        UI.CQLabel(
            change_status(comparison), textFormat=Qt.TextFormat.PlainText,
            objectName="compare:status", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True,
        )
        UI.CQPushButton(
            "Copy ←", enabled=can_copy, toolTip="Copy the selected change from right to left",
            accessibleName="Copy change from right to left", objectName="compare:copy-left",
            on_clicked=lambda: runtime.copy_change("right"),
        )
        UI.CQPushButton(
            "Copy →", enabled=can_copy, toolTip="Copy the selected change from left to right",
            accessibleName="Copy change from left to right", objectName="compare:copy-right",
            on_clicked=lambda: runtime.copy_change("left"),
        )


@pyrolyze
def file_toolbar() -> None:
    with UI.CQHBoxLayout(spacing=12):
        push_grip_context("left", file_controls)
        push_grip_context("right", file_controls)
