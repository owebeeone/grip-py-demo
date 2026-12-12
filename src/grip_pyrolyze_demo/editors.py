"""Connect native user-edit signals to the Grip-backed editor models."""

from collections.abc import Callable

from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from .demo_runtime import DemoRuntime


def _connect_editor(
    root: QWidget,
    name: str,
    current_text: Callable[[], str],
    edit: Callable[[str], None],
    finish: Callable[[], str],
) -> None:
    field = root.findChild(QLineEdit, name)
    if field is None:
        return
    # Reconciliation can replay a cached text property when an owned window
    # opens. Synchronize here from the latest draft, writing only on change.
    value = current_text()
    if field.text() != value:
        field.setText(value)
    if field.property("gripEditorConnected"):
        return

    def finish_editing() -> None:
        # Window activation can emit editingFinished while the field remains
        # the editor in the main window. Keep its draft across inspector visits.
        active = QApplication.activeWindow()
        if active is not None and active.objectName() == "inspector:window" and root.focusWidget() is field:
            return
        value = finish()
        if field.text() != value:
            field.setText(value)

    field.setProperty("gripEditorConnected", True)
    # The generated descriptor exposes textChanged, which also fires on model
    # writes. Only the native user-edit signal may update an editor's draft.
    field.textEdited.connect(edit)
    field.editingFinished.connect(finish_editing)


def connect_editors(root: QWidget, runtime: DemoRuntime) -> None:
    _connect_editor(
        root, "clock:count", lambda: runtime.count_input.value_for_model(str(runtime.get_count())),
        runtime.edit_count, runtime.finish_count_edit,
    )
    _connect_editor(
        root, "clock:description", lambda: runtime.description_input.value_for_model(runtime.get_description()),
        runtime.edit_description, runtime.finish_description_edit,
    )
