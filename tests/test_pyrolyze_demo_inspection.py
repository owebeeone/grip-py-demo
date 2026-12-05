"""Drive the real inspection dock while the compiled clock page is editing."""

import json
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDockWidget, QFileDialog, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTreeWidget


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
        assert count.hasFocus()
        assert runtime.count_editing
        graph_button = root.findChild(QPushButton, "inspector:graph")
        code_button = root.findChild(QPushButton, "inspector:code")
        dock = root.findChild(QDockWidget, "inspector:dock")

        QTest.mouseClick(graph_button, Qt.MouseButton.LeftButton)
        wait_for(lambda: (tree := root.findChild(QTreeWidget, "inspector:graph-tree")) is not None and tree.isVisible())
        graph = root.findChild(QTreeWidget, "inspector:graph-tree")
        assert graph.topLevelItemCount() > 0
        root.findChild(QPushButton, "inspector:refresh").click()
        assert any(
            "Provider:" in root_item.child(index).text(2)
            for root_item in (graph.topLevelItem(i) for i in range(graph.topLevelItemCount()))
            for index in range(root_item.childCount())
        )
        assert root.findChild(QLineEdit, "clock:count") is count
        assert count.hasFocus()
        assert count.text() == "-"

        QTest.mouseClick(code_button, Qt.MouseButton.LeftButton)
        wait_for(lambda: (text := root.findChild(QPlainTextEdit, "inspector:source")) is not None and text.isVisible())
        source = root.findChild(QPlainTextEdit, "inspector:source")
        assert "def clock_panel" in source.toPlainText()
        assert "def configure_description" in source.toPlainText()
        dock.close()
        assert count.hasFocus()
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
        assert "def coin_panel" in source.toPlainText()
        assert "class CoinScopes" in source.toPlainText()
        assert "class MockCoinTapFactory" in source.toPlainText()
    finally:
        host.close()
        context.close_app_contexts()
