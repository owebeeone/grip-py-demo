"""Native Qt graph view embedded in the reactive inspector window."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from grip_core.debug.qt import GripGraphView
from grip_core.debug.snapshot import GraphModel

from .demo_runtime import DemoRuntime


class DemoInspector:
    def __init__(self, runtime: DemoRuntime) -> None:
        self.runtime = runtime
        self.window: QWidget | None = None
        self.graph: GripGraphView | None = None

    def attach_window(self, window: QWidget) -> None:
        self.window = window

    def prepare_inspector(self, window: QWidget) -> None:
        window.setObjectName("inspector:window")
        if self.window is not None and isinstance(self.window.focusWidget(), QLineEdit):
            window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            QTimer.singleShot(0, self.window, self.window.activateWindow)

    def attach_graph(self, parent: QWidget) -> None:
        self.graph = GripGraphView(self.runtime.grok, parent)
        QVBoxLayout(parent).addWidget(self.graph)

    def detach_graph(self, parent: QWidget) -> None:
        if self.graph is not None and self.graph.parentWidget() is parent:
            self.graph = None

    def dump_graph(self) -> None:
        if self.graph is not None:
            self.graph.prompt_save(parent=self.window)
            return
        filename, _ = QFileDialog.getSaveFileName(self.window, "Dump Graph", "grip-graph.json", "JSON (*.json)")
        if filename:
            try:
                GraphModel(self.runtime.grok).refresh().write_json(Path(filename))
            except (OSError, ValueError) as error:
                QMessageBox.warning(self.window, "Graph could not be saved", str(error))
