"""Drive the real reactive inspector window while the compiled clock page is editing."""

import json
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTreeWidget


def wait_for(condition: Callable[[], bool], timeout: float = 10) -> None:
    # Renders land on the event loop; a fixed sleep is too short under -X dev.
    deadline = monotonic() + timeout
    while not condition():
        if monotonic() >= deadline:
            raise AssertionError("demo update did not arrive")
        QTest.qWait(10)


def test_graph_source_and_dump_preserve_the_running_example(
    tmp_path: Path, monkeypatch,
) -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, context, runtime = build_app_host()
    try:
        host.show()
        runtime.set_tab("clock")
        root = host.root_widget
        # A hidden widget cannot take focus, so wait until the page is shown.
        wait_for(lambda: (field := root.findChild(QLineEdit, "clock:count")) is not None and field.isVisible())
        count = root.findChild(QLineEdit, "clock:count")
        count.setFocus()
        count.selectAll()
        QTest.keyClicks(count, "-")
        wait_for(count.hasFocus)
        assert runtime.count_editing
        graph_button = root.findChild(QPushButton, "inspector:graph")
        code_button = root.findChild(QPushButton, "inspector:code")
        central = root.centralWidget()
        original_size = central.size()

        def inspectors():
            return [w for w in host.app.topLevelWidgets()
                    if w.objectName() == "inspector:window" and w.isVisible()]

        assert not inspectors()

        QTest.mouseClick(graph_button, Qt.MouseButton.LeftButton)
        wait_for(lambda: len(inspectors()) == 1)
        inspector, = inspectors()
        assert inspector.windowHandle().transientParent() == root.windowHandle()
        assert central.size() == original_size
        wait_for(lambda: (tree := inspector.findChild(QTreeWidget, "inspector:graph-tree")) is not None and tree.isVisible())
        graph = inspector.findChild(QTreeWidget, "inspector:graph-tree")
        assert graph.topLevelItemCount() > 0
        inspector.findChild(QPushButton, "inspector:refresh").click()
        assert any(
            "Provider:" in root_item.child(index).text(2)
            for root_item in (graph.topLevelItem(i) for i in range(graph.topLevelItemCount()))
            for index in range(root_item.childCount())
        )
        assert root.findChild(QLineEdit, "clock:count") is count
        wait_for(count.hasFocus)
        assert count.text() == "-"

        QTest.mouseClick(code_button, Qt.MouseButton.LeftButton)
        wait_for(lambda: (text := inspector.findChild(QPlainTextEdit, "inspector:source")) is not None and text.isVisible())
        source = inspector.findChild(QPlainTextEdit, "inspector:source")
        assert "def clock_panel" in source.toPlainText()
        assert "def configure_description" in source.toPlainText()
        assert inspectors() == [inspector]
        inspector.close()
        wait_for(lambda: not inspectors() and code_button.text() == "View Code")
        assert central.size() == original_size
        wait_for(count.hasFocus)
        assert count.text() == "-"
        assert count.cursorPosition() == 1

        QTest.keyClicks(count, "2")
        assert runtime.get_count() == -2
        destination = tmp_path / "graph.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(destination), "JSON"))
        root.findChild(QPushButton, "inspector:dump").click()
        payload = json.loads(destination.read_text())
        assert any(drip["grip"] == "Grip(Count)" and drip["value"] == -2 for drip in payload["nodes"]["drips"])

        runtime.set_tab("coins")
        wait_for(lambda: (price := root.findChild(QLabel, "coins:A:price")) is not None and price.isVisible())
        code_button.click()
        wait_for(lambda: len(inspectors()) == 1)
        source = inspectors()[0].findChild(QPlainTextEdit, "inspector:source")
        assert "def coin_panel" in source.toPlainText()
        assert "class CoinScopes" in source.toPlainText()
        assert "class MockCoinTapFactory" in source.toPlainText()
        runtime.set_tab("calc")
        wait_for(lambda: "def calculator_panel" in source.toPlainText())
        code_button.click()
        wait_for(lambda: not inspectors())
        graph_button.click()
        wait_for(lambda: len(inspectors()) == 1)
        root.close()
        wait_for(lambda: not inspectors())
    finally:
        host.close()
        context.close_app_contexts()
