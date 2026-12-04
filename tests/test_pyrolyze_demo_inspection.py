"""Drive the real inspection dock while the compiled clock page is editing."""

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDockWidget, QFileDialog, QLineEdit, QPlainTextEdit, QPushButton, QTreeWidget


def test_graph_source_and_dump_preserve_the_running_example(
    tmp_path: Path, monkeypatch,
) -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, context, runtime = build_app_host()
    try:
        host.show()
        runtime.set_tab("clock")
        QTest.qWait(30)
        root = host.root_widget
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
        QTest.qWait(30)
        graph = root.findChild(QTreeWidget, "inspector:graph-tree")
        assert graph.isVisible()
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
        QTest.qWait(30)
        source = root.findChild(QPlainTextEdit, "inspector:source")
        assert source.isVisible()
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
        QTest.qWait(30)
        code_button.click()
        assert "def coin_panel" in source.toPlainText()
        assert "class CoinScopes" in source.toPlainText()
        assert "class MockCoinTapFactory" in source.toPlainText()
    finally:
        host.close()
        context.close_app_contexts()
