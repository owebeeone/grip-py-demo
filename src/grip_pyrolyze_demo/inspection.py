"""Desktop inspection dock that stays separate from the retained example tree."""

from typing import Literal

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QToolBar,
)

from grip_core.debug.qt import GripGraphView

from .demo_runtime import DemoRuntime
from .grips import TabName
from .source_view import page_source


class _InspectorDock(QDockWidget):
    panel_closed = Signal()

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        if event.isAccepted():
            self.panel_closed.emit()


class DemoInspector(QObject):
    def __init__(self, window: QMainWindow, runtime: DemoRuntime) -> None:
        super().__init__(window)
        self._window = window
        self._runtime = runtime
        self._mode: Literal["graph", "code"] | None = None
        self._source_tab: TabName | None = None
        self.dock = _InspectorDock("Demo inspector", window)
        self.dock.setObjectName("inspector:dock")
        self.dock.panel_closed.connect(self._dock_closed)
        self._stack = QStackedWidget(self.dock)
        self.graph = GripGraphView(runtime.grok, self._stack)
        self._stack.addWidget(self.graph)
        self.source = QPlainTextEdit(self._stack)
        self.source.setReadOnly(True)
        self.source.setObjectName("inspector:source")
        self.source.setAccessibleName("Current example source")
        self._stack.addWidget(self.source)
        self.dock.setWidget(self._stack)
        window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.hide()

        toolbar = QToolBar("Example inspection", window)
        toolbar.setObjectName("inspector:toolbar")
        toolbar.setMovable(False)
        self._graph_button = QPushButton("Show Graph", toolbar)
        self._graph_button.setObjectName("inspector:graph")
        self._code_button = QPushButton("View Code", toolbar)
        self._code_button.setObjectName("inspector:code")
        dump_button = QPushButton("Dump Graph", toolbar)
        dump_button.setObjectName("inspector:dump")
        for button in (self._graph_button, self._code_button, dump_button):
            # Opening the dock must not commit a focused draft.
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            toolbar.addWidget(button)
        self._graph_button.clicked.connect(self.toggle_graph)
        self._code_button.clicked.connect(self.toggle_source)
        dump_button.clicked.connect(self.dump_graph)
        window.addToolBar(Qt.ToolBarArea.BottomToolBarArea, toolbar)

    def toggle_graph(self) -> None:
        if self._mode == "graph":
            self.close_panel()
            return
        self._mode = "graph"
        self.dock.setWindowTitle("Live GRIP graph")
        self._stack.setCurrentWidget(self.graph)
        self._graph_button.setText("Hide Graph")
        self._code_button.setText("View Code")
        self.dock.show()

    def toggle_source(self) -> None:
        if self._mode == "code":
            self.close_panel()
            return
        self._mode = "code"
        self._graph_button.setText("Show Graph")
        self._code_button.setText("Hide Code")
        self.dock.setWindowTitle("Example source")
        self._stack.setCurrentWidget(self.source)
        self.sync_page()
        self.dock.show()

    def sync_page(self) -> None:
        if self._mode == "code":
            tab = self._runtime.get_tab()
            if tab != self._source_tab:
                self.source.setPlainText(page_source(tab))
                self._source_tab = tab

    def close_panel(self) -> None:
        self._dock_closed()
        self.dock.hide()

    def _dock_closed(self) -> None:
        self._mode = None
        self._graph_button.setText("Show Graph")
        self._code_button.setText("View Code")

    def dump_graph(self) -> None:
        self.graph.prompt_save(fresh=self._mode != "graph", parent=self._window)
