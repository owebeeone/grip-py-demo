#@pyrolyze
# Inspired by the two-way file view in Meld Qt.
# https://github.com/Alexander-r/meld-qt
"""Bind the comparison GRIP to Qt file controls and retained editors."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPlainTextEdit

from grip_pyrolyze import use_grip
from pyrolyze.api import pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .model import COMPARISON, UNDO_AVAILABLE, Comparison, Document, FileCompareRuntime, Side
from .widgets import compare_editors
from .window import comparison_window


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
def file_controls(runtime: FileCompareRuntime, document: Document, side: Side) -> None:
    undo_available = use_grip(UNDO_AVAILABLE, runtime.context)
    can_undo = getattr(undo_available, side) == document.generation
    title = f"{side.capitalize()} · {document.path.name if document.path else 'Untitled'}"
    if document.dirty:
        title += " *"

    with UI.CQHBoxLayout(spacing=6):
        UI.CQLabel(
            title, maximumWidth=230, textFormat=Qt.TextFormat.PlainText,
            toolTip=str(document.path) if document.path else title,
            objectName=f"compare:{side}:filename",
        )
        UI.CQPushButton(
            "Open…", accessibleName=f"Open {side} file", objectName=f"compare:{side}:open",
            on_clicked=lambda: open_document(runtime, side),
        )
        UI.CQPushButton(
            "Save", accessibleName=f"Save {side} file", objectName=f"compare:{side}:save",
            enabled=document.dirty or document.path is None,
            on_clicked=lambda: save_document(runtime, side),
        )
        UI.CQPushButton(
            "Save As…", accessibleName=f"Save {side} file as", objectName=f"compare:{side}:save-as",
            on_clicked=lambda: save_document(runtime, side, choose_path=True),
        )
        UI.CQPushButton(
            "Undo", accessibleName=f"Undo edit in {side} pane", objectName=f"compare:{side}:undo",
            enabled=can_undo,
            on_clicked=lambda: undo_document(side),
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
            objectName="compare:status", wordWrap=True,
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
def file_compare(runtime: FileCompareRuntime) -> None:
    comparison = use_grip(COMPARISON, runtime.context)

    def edit(event: tuple[Side, int, str]) -> None:
        runtime.edit(*event)

    with comparison_window(lambda: confirm_discard(runtime, ("left", "right"))):
        with UI.CQWidget():
            with UI.CQVBoxLayout(spacing=8):
                with UI.CQHBoxLayout(spacing=12):
                    file_controls(runtime, comparison.left, "left")
                    file_controls(runtime, comparison.right, "right")
                comparison_controls(runtime, comparison)
                compare_editors(comparison, edit, runtime.select_change, runtime.set_undo_available)
