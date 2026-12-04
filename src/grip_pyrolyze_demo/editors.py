"""Connect native user-edit signals to the Grip-backed editor models."""

from collections.abc import Callable

from PySide6.QtWidgets import QLineEdit, QWidget

from .demo_runtime import DemoRuntime


def _connect_editor(
    root: QWidget,
    name: str,
    edit: Callable[[str], None],
    finish: Callable[[], str],
) -> None:
    field = root.findChild(QLineEdit, name)
    if field is None or field.property("gripEditorConnected"):
        return

    def finish_editing() -> None:
        value = finish()
        if field.text() != value:
            field.setText(value)

    field.setProperty("gripEditorConnected", True)
    # The generated descriptor exposes textChanged, which also fires on model
    # writes. Only the native user-edit signal may update an editor's draft.
    field.textEdited.connect(edit)
    field.editingFinished.connect(finish_editing)


def connect_editors(root: QWidget, runtime: DemoRuntime) -> None:
    _connect_editor(root, "clock:count", runtime.edit_count, runtime.finish_count_edit)
    _connect_editor(root, "clock:description", runtime.edit_description, runtime.finish_description_edit)
