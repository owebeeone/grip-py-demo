"""Exercise file comparison through the native PyRolyze demo."""

from codecs import BOM_UTF8
from collections.abc import Callable
from pathlib import Path
from time import monotonic, sleep

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QPalette, QTextCharFormat, QTextCursor, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QWidget

from grip_file_compare_demo.documents import Document
from grip_file_compare_demo.main import build_app_root
from grip_file_compare_demo.model import Comparison, FileCompareRuntime, Hunk


def test_compare_open_navigate_copy_undo_and_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    left_path = tmp_path / "left.txt"
    right_path = tmp_path / "right.txt"
    left_text = "Header 🚀\nleft start\nunchanged\nleft end"
    right_text = "Header 🚀\nright start\nunchanged\nright end"
    left_path.write_text(left_text, encoding="utf-8")
    right_path.write_bytes(BOM_UTF8 + right_text.replace("\n", "\r\n").encode())
    paths = {"Open left file": left_path, "Open right file": right_path}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda _parent, title, _directory: (str(paths[title]), ""))
    warnings: list[str] = []

    def cancel(_parent: object, title: str, _message: str, *_args: object) -> QMessageBox.StandardButton:
        warnings.append(title)
        return QMessageBox.StandardButton.Cancel

    monkeypatch.setattr(QMessageBox, "warning", cancel)

    runtime = FileCompareRuntime()
    try:
        root = build_app_root(runtime)
        try:
            root.host.show()
            window = root.windows[0]
            status = window.findChild(QLabel, "compare:status")
            left = window.findChild(QPlainTextEdit, "compare:left:editor")
            right = window.findChild(QPlainTextEdit, "compare:right:editor")
            left_filename = window.findChild(QLabel, "compare:left:filename")
            right_filename = window.findChild(QLabel, "compare:right:filename")
            left_save = window.findChild(QPushButton, "compare:left:save")
            right_save = window.findChild(QPushButton, "compare:right:save")
            left_undo = window.findChild(QPushButton, "compare:left:undo")
            right_undo = window.findChild(QPushButton, "compare:right:undo")

            def click(name: str) -> None:
                window.findChild(QPushButton, f"compare:{name}").click()

            def click_line(editor: QPlainTextEdit, line: int, surface: QWidget | None = None) -> None:
                block = editor.document().findBlockByNumber(line)
                bounds = editor.blockBoundingGeometry(block).translated(editor.contentOffset())
                viewport = editor.viewport()
                target = viewport if surface is None else surface
                offset = viewport.mapTo(window, QPoint()).y() - target.mapTo(window, QPoint()).y()
                QTest.mouseClick(
                    target, Qt.MouseButton.LeftButton, pos=QPoint(8, round(offset + bounds.center().y())),
                )

            def wait_for(condition: Callable[[], bool]) -> None:
                deadline = monotonic() + 4
                while not condition():
                    if monotonic() >= deadline:
                        pytest.fail(f"comparison update did not arrive ({status.text()})")
                    root.host.app.processEvents()
                    sleep(0.01)

            def wait_for_pane_controls(*, right_dirty: bool = False) -> None:
                right_title = f"Right · {right_path.name}" + (" *" if right_dirty else "")
                wait_for(lambda: (
                    left_filename.text() == f"Left · {left_path.name}"
                    and right_filename.text() == right_title
                    and not left_save.isEnabled()
                    and right_save.isEnabled() == right_dirty
                ))

            click("left:open")
            click("right:open")
            wait_for(lambda: status.text() == "Change 1 of 2" and right.toPlainText() == right_text)
            wait_for_pane_controls()
            assert left.toPlainText() == left_text
            assert left.extraSelections() and right.extraSelections()
            assert not left_undo.isEnabled() and not right_undo.isEnabled()

            click("next")
            wait_for(lambda: status.text() == "Change 2 of 2")
            click_line(right, 1)
            wait_for(lambda: status.text() == "Change 1 of 2")
            click_line(left, 3)
            wait_for(lambda: status.text() == "Change 2 of 2")
            assert left.textCursor().blockNumber() == 3
            line_numbers = window.findChild(QWidget, "compare:right:line-numbers")
            assert line_numbers is not None
            click_line(right, 1, line_numbers)
            wait_for(lambda: status.text() == "Change 1 of 2")

            click_line(left, 2)
            # Below the last line, Qt still places the caret on the last block.
            blank = QPoint(8, right.viewport().height() - 4)
            QTest.mouseClick(right.viewport(), Qt.MouseButton.LeftButton, pos=blank)
            QTest.qWait(30)
            assert right.textCursor().blockNumber() == 3
            assert status.text() == "Change 1 of 2"

            gutter = window.findChild(QWidget, "compare:gutter")
            click_line(left, 3, gutter)
            wait_for(lambda: status.text() == "Change 2 of 2")

            click("copy-right")
            merged = right_text.replace("right end", "left end")
            wait_for(lambda: right.toPlainText() == merged and status.text() == "Change 1 of 1")
            wait_for_pane_controls(right_dirty=True)
            wait_for(right_undo.isEnabled)
            assert runtime.document("right").dirty
            assert not left_undo.isEnabled()

            click("right:open")
            assert warnings == ["Unsaved changes"]
            assert runtime.document("right").text == merged

            click("right:undo")
            wait_for(lambda: right.toPlainText() == right_text and status.text() == "Change 2 of 2")
            wait_for_pane_controls()
            wait_for(lambda: not right_undo.isEnabled())
            assert not runtime.document("right").dirty
            right.redo()
            wait_for(lambda: right.toPlainText() == merged and status.text() == "Change 1 of 1")
            wait_for_pane_controls(right_dirty=True)
            wait_for(right_undo.isEnabled)

            click("right:save")
            wait_for_pane_controls()
            assert not runtime.document("right").dirty
            assert right_path.read_bytes() == BOM_UTF8 + merged.replace("\n", "\r\n").encode()
            assert left_path.read_text(encoding="utf-8") == left_text
            assert window.findChild(QPlainTextEdit, "compare:right:editor") is right
            assert right_undo.isEnabled()

            click("right:open")
            wait_for(lambda: not right_undo.isEnabled() and not right.document().isUndoAvailable())
        finally:
            root.close()
    finally:
        runtime.close()


def test_save_preserves_an_external_edit(tmp_path: Path) -> None:
    path = tmp_path / "changed.txt"
    path.write_text("Original\n", encoding="utf-8")
    runtime = FileCompareRuntime()
    try:
        runtime.load("left", path)
        generation = runtime.document("left").generation
        runtime.edit("left", generation, "In the editor\n")
        path.write_text("On disk\n", encoding="utf-8")

        with pytest.raises(OSError, match="changed on disk"):
            runtime.save("left")

        assert path.read_text(encoding="utf-8") == "On disk\n"
        assert runtime.document("left").dirty
    finally:
        runtime.close()


def test_close_request_keeps_dirty_window_open_until_discard(monkeypatch: pytest.MonkeyPatch) -> None:
    answer = QMessageBox.StandardButton.Cancel
    prompts: list[str] = []

    def choose(_parent: QWidget, _title: str, message: str, *_args: object) -> QMessageBox.StandardButton:
        prompts.append(message)
        return answer

    monkeypatch.setattr(QMessageBox, "warning", choose)
    runtime = FileCompareRuntime()
    try:
        root = build_app_root(runtime)
        try:
            root.host.show()
            window = root.windows[0]
            runtime.edit("right", runtime.document("right").generation, "Edited\n")

            assert not window.close()
            assert prompts == []
            QTest.qWait(50)
            assert len(prompts) == 1 and "right buffer" in prompts[0]
            assert window.isVisible() and runtime.document("right").dirty

            answer = QMessageBox.StandardButton.Discard
            assert not window.close()
            QTest.qWait(50)
            assert len(prompts) == 2
            assert not root.windows
        finally:
            root.close()
    finally:
        runtime.close()


def test_open_rejects_a_separator_the_editor_cannot_preserve(tmp_path: Path) -> None:
    file = tmp_path / "paragraphs.txt"
    file.write_text("First\u2029Second", encoding="utf-8")
    runtime = FileCompareRuntime()
    try:
        with pytest.raises(ValueError, match="Unicode paragraph separators"):
            runtime.load("left", file)
        assert runtime.document("left").path is None
    finally:
        runtime.close()


def test_connectors_follow_native_line_heights_after_scrolling() -> None:
    from grip_file_compare_demo.widgets import CompareEditors

    app = QApplication.instance() or QApplication([])
    left_lines = [f"Left and right line {index}" for index in range(800)]
    right_lines = left_lines[:530] + [f"Added line {index}" for index in range(7)] + left_lines[530:]
    right_lines[534] += "\u2028continued on a second visual line"
    right_lines[633] = "Changed on the right"
    comparison = Comparison(
        left=Document.sample("\n".join(left_lines), 1),
        right=Document.sample("\n".join(right_lines), 2),
        hunks=(Hunk("insert", 530, 530, 530, 537), Hunk("replace", 626, 627, 633, 634)),
        active=1,
        pending=False,
    )
    editors = CompareEditors()
    try:
        editors.resize(920, 840)
        editors.set_comparison(comparison)
        editors.show()
        app.processEvents()
        left = editors.findChild(QPlainTextEdit, "compare:left:editor")
        right = editors.findChild(QPlainTextEdit, "compare:right:editor")
        gutter = editors.findChild(QWidget, "compare:gutter")

        left_edge = left.viewport().mapTo(editors, QPoint(left.viewport().width(), 0)).x()
        gutter_left = gutter.mapTo(editors, QPoint()).x()
        gutter_right = gutter.mapTo(editors, QPoint(gutter.width(), 0)).x()
        right_edge = right.mapTo(editors, QPoint()).x()
        assert 0 <= gutter_left - left_edge <= 2
        assert 0 <= right_edge - gutter_right <= 2

        left.verticalScrollBar().setValue(514)
        app.processEvents()
        viewport = left.viewport()
        block = left.document().findBlockByNumber(530)
        boundary = left.blockBoundingGeometry(block).translated(left.contentOffset()).top()
        viewport_image = viewport.grab().toImage()
        scale = viewport_image.devicePixelRatio()
        marker_x = viewport_image.width() // 2
        background = viewport.palette().color(QPalette.ColorRole.Base)
        marker_rows = [
            y for y in range(round((boundary - 3) * scale), round((boundary + 3) * scale))
            if viewport_image.pixelColor(marker_x, y) != background
        ]
        assert 1 <= len(marker_rows) <= round(3 * scale)
        marker_y = marker_rows[len(marker_rows) // 2] / scale
        gutter_offset = viewport.mapTo(editors, QPoint()).y() - gutter.mapTo(editors, QPoint()).y()
        connector_image = gutter.grab().toImage()
        assert connector_image.pixelColor(0, round((marker_y + gutter_offset) * scale)) != gutter.palette().color(
            QPalette.ColorRole.Window,
        )
        selections: list[tuple[int, Hunk]] = []
        editors.change_selected.connect(selections.append)
        QTest.mouseClick(
            viewport, Qt.MouseButton.LeftButton, pos=QPoint(viewport.width() // 2, round(marker_y)),
        )
        assert selections == [(0, comparison.hunks[0])]

        large_text = QTextCharFormat()
        large_text.setFontPointSize(26)
        for editor, offset in ((left, 0), (right, 7)):
            for line in (605, 611, 617, 623):
                cursor = QTextCursor(editor.document().findBlockByNumber(line + offset))
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                cursor.mergeCharFormat(large_text)
        app.processEvents()

        left.verticalScrollBar().setValue(600)
        app.processEvents()
        assert left.firstVisibleBlock().blockNumber() == 600
        assert right.firstVisibleBlock().blockNumber() == 607

        image = gutter.grab().toImage()
        scale = image.devicePixelRatio()
        background = gutter.palette().color(QPalette.ColorRole.Window)
        for editor, line, x in ((left, 626, 2), (right, 633, gutter.width() - 3)):
            block = editor.document().findBlockByNumber(line)
            bounds = editor.blockBoundingGeometry(block).translated(editor.contentOffset())
            offset = editor.viewport().mapTo(editors, QPoint()).y() - gutter.mapTo(editors, QPoint()).y()
            center = round((offset + bounds.center().y()) * scale)
            above = round((offset + bounds.top() - 4) * scale)
            assert image.pixelColor(round(x * scale), center) != background
            assert image.pixelColor(round(x * scale), above) == background
            if editor is right:
                # The line numbers sit between the right-hand text and connector.
                frame = editors.grab().toImage()
                number_strip = round((right_edge + 2) * scale)
                gutter_top = round(gutter.mapTo(editors, QPoint()).y() * scale)
                assert frame.pixelColor(number_strip, gutter_top + center) != frame.pixelColor(
                    number_strip, gutter_top + above,
                )

        pointer = gutter.rect().center()
        wheel = QWheelEvent(
            QPointF(pointer), QPointF(gutter.mapToGlobal(pointer)), QPoint(), QPoint(0, -120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
        )
        app.sendEvent(gutter, wheel)
        app.processEvents()
        left_line = left.firstVisibleBlock().blockNumber()
        assert left_line > 600
        assert right.firstVisibleBlock().blockNumber() == left_line + 7
    finally:
        editors.close()
