"""Exercise comparison and linked scrolling through generated Qt widgets."""

from codecs import BOM_UTF8
from collections.abc import Callable
from math import isclose
from pathlib import Path
from time import monotonic, sleep

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QWidget

from grip_file_compare_coordination_demo.main import build_app_root
from grip_file_compare_coordination_demo.model import COMPARISON, CoordinationRuntime
from grip_file_compare_coordination_demo.qt_ports import connector_paths


@pytest.fixture
def wait_for() -> Callable[[Callable[[], bool], str], None]:
    def wait_for_update(condition: Callable[[], bool], description: str) -> None:
        deadline = monotonic() + 4
        while not condition():
            if monotonic() >= deadline:
                pytest.fail(description)
            QApplication.processEvents()
            sleep(0.01)

    return wait_for_update


@pytest.mark.parametrize("dirty", [False, True], ids=["clean", "unsaved"])
def test_window_closes_with_a_queued_render(
    dirty: bool, monkeypatch: pytest.MonkeyPatch, wait_for: Callable[[Callable[[], bool], str], None],
) -> None:
    runtime = CoordinationRuntime()
    try:
        root = build_app_root(runtime)
        try:
            root.host.show()
            (window,) = root.windows
            answers = iter((QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard))
            prompts = []
            queued = []

            def respond(_parent: QWidget, title: str, _text: str, *_args: object) -> QMessageBox.StandardButton:
                prompts.append(title)
                return next(answers)

            monkeypatch.setattr(QMessageBox, "warning", respond)
            if dirty:
                editor = window.findChild(QPlainTextEdit, "coordination:left:editor")
                editor.insertPlainText("Unsaved text")
                edited_text = editor.toPlainText()
                assert runtime.files.document("left").dirty
                assert not window.close()
                wait_for(lambda: len(prompts) == 1, "unsaved changes prompt did not arrive")
                assert window.isVisible() and editor.toPlainText() == edited_text
                assert root.windows == (window,)

            root.post_flush(lambda: queued.append("ran"))
            assert not window.close()
            wait_for(lambda: not root.windows and queued == ["ran"], "window did not close with a render pending")
            QApplication.processEvents()
            assert window not in [widget for widget in QApplication.topLevelWidgets() if widget.isVisible()]
            assert root.windows == ()
            assert prompts == (["Unsaved changes", "Unsaved changes"] if dirty else [])
        finally:
            root.close()
    finally:
        runtime.close()


def test_coordinate_native_editors_and_gutter(wait_for: Callable[[Callable[[], bool], str], None]) -> None:
    runtime = CoordinationRuntime()
    try:
        root = build_app_root(runtime)
        try:
            root.host.show()
            (window,) = root.windows
            splitter = window.findChild(QSplitter, "coordination:splitter")
            left = window.findChild(QPlainTextEdit, "coordination:left:editor")
            right = window.findChild(QPlainTextEdit, "coordination:right:editor")
            gutter = window.findChild(QLabel, "coordination:gutter")
            status = window.findChild(QLabel, "compare:status")
            undo_left = window.findChild(QPushButton, "compare:left:undo")
            undo_right = window.findChild(QPushButton, "compare:right:undo")
            comparison = runtime.grok.query(COMPARISON, runtime.context)

            assert isinstance(splitter, QSplitter)
            assert type(left) is type(right) is QPlainTextEdit
            assert type(gutter) is QLabel
            assert [splitter.widget(index) for index in range(splitter.count())] == [left, gutter, right]

            def wheel_gutter(
                *, angle: int = 0, pixels: int = 0,
                phase: Qt.ScrollPhase = Qt.ScrollPhase.NoScrollPhase,
            ) -> None:
                position = QPointF(gutter.rect().center())
                event = QWheelEvent(
                    position, gutter.mapToGlobal(position), QPoint(0, pixels), QPoint(0, angle),
                    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, phase, False,
                )
                event.ignore()
                root.host.app.sendEvent(gutter, event)
                assert event.isAccepted()

            def linked_at(left_line: int) -> bool:
                return (left.firstVisibleBlock().blockNumber(), right.firstVisibleBlock().blockNumber()) == (
                    left_line, left_line + 1,
                )

            wait_for(
                lambda: status.text() == "Change 1 of 2" and bool(left.extraSelections())
                and bool(right.extraSelections()) and comparison.get().left is not None
                and comparison.get().right is not None and gutter.pixmap().height() > 1,
                "The initial editors and gutter did not settle",
            )
            assert not undo_left.isEnabled() and not undo_right.isEnabled()

            _, _, path = tuple(connector_paths(comparison.get()))[1]
            point = path.boundingRect().center()
            assert path.contains(point)
            image = gutter.pixmap().toImage()
            assert image.rect().contains(point.toPoint())
            assert image.pixelColor(point.toPoint()) != image.pixelColor(0, 0)
            QTest.mouseClick(gutter, Qt.MouseButton.LeftButton, pos=point.toPoint())
            wait_for(lambda: status.text() == "Change 2 of 2", "The gutter did not select the second hunk")

            first_change = comparison.get().hunks[0]
            block = right.document().findBlockByNumber(first_change.right_start)
            y = right.blockBoundingGeometry(block).translated(right.contentOffset()).center().y()
            QTest.mouseClick(right.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(8, round(y)))
            wait_for(lambda: status.text() == "Change 1 of 2", "The editor did not select the first hunk")

            initial_left, initial_right = left.toPlainText(), right.toPlainText()
            start_time = left.document().find("08:30")
            assert start_time.hasSelection()
            left.setTextCursor(start_time)
            left.insertPlainText("09:00")
            wait_for(
                lambda: status.text() == "Change 1 of 1" and undo_left.isEnabled(),
                "The text edit did not recompute the diff and enable Undo",
            )
            assert right.toPlainText() == initial_right
            assert not undo_right.isEnabled()
            undo_left.click()
            wait_for(
                lambda: left.toPlainText() == initial_left and not undo_left.isEnabled()
                and status.text() == "Change 1 of 2",
                "The local Undo command did not restore the native editor and its diff",
            )

            # Both lines are below the changed rows and leave room for the queued wheel steps.
            anchor = 20
            left.verticalScrollBar().setValue(anchor - 2)
            wait_for(lambda: linked_at(anchor - 2), "Left scrolling did not map to the corresponding right line")
            right.verticalScrollBar().setValue(anchor + 1)
            wait_for(
                lambda: linked_at(anchor) and runtime.scroll_target("left") == anchor,
                "Right scrolling did not map to the corresponding left line",
            )

            steps = root.host.app.wheelScrollLines()
            wheel_gutter(angle=-120)
            wheel_gutter(angle=-120)
            assert runtime.scroll_target("left") == anchor + 2 * steps
            wait_for(lambda: linked_at(anchor + 2 * steps), "Gutter wheel steps did not accumulate before a flush")
            wheel_gutter(angle=120)
            wheel_gutter(angle=120)
            wait_for(lambda: linked_at(anchor), "Scrolling the gutter up did not restore the linked positions")

            # The editor rounds the target while the GRIP retains fractional lines.
            line_height = comparison.get().left.line_height
            pixels = int(line_height / 3) + 1
            expected = anchor + 2 * pixels / line_height
            wheel_gutter(phase=Qt.ScrollPhase.ScrollBegin)
            wheel_gutter(pixels=-pixels, phase=Qt.ScrollPhase.ScrollUpdate)
            assert isclose(runtime.scroll_target("left"), anchor + pixels / line_height)
            wheel_gutter(pixels=-pixels, phase=Qt.ScrollPhase.ScrollUpdate)
            wait_for(lambda: linked_at(round(expected)), "Pixel-only trackpad deltas did not scroll both panes")
            assert isclose(runtime.scroll_target("left"), expected)
            wheel_gutter(phase=Qt.ScrollPhase.ScrollEnd)
            wheel_gutter(phase=Qt.ScrollPhase.ScrollBegin)
            wheel_gutter(pixels=pixels, phase=Qt.ScrollPhase.ScrollUpdate)
            wheel_gutter(pixels=pixels, phase=Qt.ScrollPhase.ScrollUpdate)
            wait_for(lambda: linked_at(anchor), "Scrolling the trackpad up did not restore both positions")
            wheel_gutter(phase=Qt.ScrollPhase.ScrollEnd)

            # A direct scrollbar move supersedes a queued gutter target.
            wheel_gutter(pixels=-pixels)
            rebased = 12
            left.verticalScrollBar().setValue(rebased)
            assert runtime.scroll_target("left") == rebased
            wait_for(
                lambda: linked_at(rebased) and runtime.scroll_target("right") == rebased + 1,
                "Direct scrolling did not rebase both targets",
            )
            wheel_gutter(angle=-120)
            wait_for(lambda: linked_at(rebased + steps), "Gutter scrolling jumped to a stale target")

            left.verticalScrollBar().setValue(0)
            wait_for(
                lambda: comparison.get().left.first == comparison.get().right.first == 0,
                "The two pane viewports did not return to the top",
            )
            QTest.mouseClick(gutter, Qt.MouseButton.LeftButton, pos=point.toPoint())
            wait_for(lambda: status.text() == "Change 2 of 2", "Gutter clicks stopped selecting after scrolling")

            left.selectAll()
            left.insertPlainText("Field station briefing\n")
            wait_for(
                lambda: comparison.get().left.scroll_limit == 0,
                "The short pane did not report its new scroll limit",
            )
            wheel_gutter(angle=-120)
            wait_for(
                lambda: right.verticalScrollBar().value() == steps,
                "The gutter did not scroll the other pane at the boundary",
            )
            assert left.verticalScrollBar().value() == 0
            assert window.findChild(QPlainTextEdit, "coordination:left:editor") is left
            assert window.findChild(QPlainTextEdit, "coordination:right:editor") is right
            assert window.findChild(QLabel, "coordination:gutter") is gutter
        finally:
            root.close()
    finally:
        runtime.close()


def test_file_controls_match_file_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wait_for: Callable[[Callable[[], bool], str], None],
) -> None:
    left_path = tmp_path / "source-left.txt"
    right_path = tmp_path / "source-right.txt"
    saved_path = tmp_path / "copy.txt"
    left_text = "Heading\nleft start\nShared\nleft end\n"
    right_text = "Heading\nright start\nShared\nright end\n"
    right_bytes = BOM_UTF8 + right_text.replace("\n", "\r\n").encode()
    left_path.write_text(left_text, encoding="utf-8")
    right_path.write_bytes(right_bytes)
    paths = {"Open left file": left_path, "Open right file": right_path}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda _parent, title, _directory: (str(paths[title]), ""))
    save_requests: list[tuple[str, Path]] = []

    def choose_destination(_parent: QWidget, title: str, initial: str) -> tuple[str, str]:
        save_requests.append((title, Path(initial)))
        return str(saved_path), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_destination)
    warnings: list[str] = []

    def discard(_parent: QWidget, title: str, _message: str, *_args: object) -> QMessageBox.StandardButton:
        warnings.append(title)
        return QMessageBox.StandardButton.Discard

    monkeypatch.setattr(QMessageBox, "warning", discard)

    runtime = CoordinationRuntime()
    try:
        root = build_app_root(runtime)
        try:
            root.host.show()
            (window,) = root.windows
            splitter = window.findChild(QSplitter, "coordination:splitter")
            left = window.findChild(QPlainTextEdit, "coordination:left:editor")
            right = window.findChild(QPlainTextEdit, "coordination:right:editor")
            gutter = window.findChild(QLabel, "coordination:gutter")
            status = window.findChild(QLabel, "compare:status")
            left_filename = window.findChild(QLabel, "compare:left:filename")
            right_filename = window.findChild(QLabel, "compare:right:filename")
            captions = {
                "previous": "Previous change", "next": "Next change", "copy-left": "Copy ←", "copy-right": "Copy →",
            }
            for side in ("left", "right"):
                for action, caption in (("open", "Open…"), ("save", "Save"), ("save-as", "Save As…"), ("undo", "Undo")):
                    captions[f"{side}:{action}"] = caption
            buttons = {name: window.findChild(QPushButton, f"compare:{name}") for name in captions}
            assert {name: button.text() for name, button in buttons.items()} == captions
            assert type(left) is type(right) is QPlainTextEdit
            assert type(gutter) is QLabel

            buttons["left:open"].click()
            buttons["right:open"].click()
            wait_for(
                lambda: left.toPlainText() == left_text and right.toPlainText() == right_text
                and left_filename.text() == f"Left · {left_path.name}"
                and right_filename.text() == f"Right · {right_path.name}" and status.text() == "Change 1 of 2",
                "Open did not load both documents and update the file controls",
            )

            def bounds(widget: QWidget) -> QRect:
                return QRect(widget.mapTo(window, QPoint()), widget.size())

            toolbar = [bounds(widget) for widget in (
                buttons["previous"], buttons["next"], status, buttons["copy-left"], buttons["copy-right"],
            )]
            assert all(before.right() < after.left() for before, after in zip(toolbar, toolbar[1:]))
            assert max(rect.top() for rect in toolbar) <= min(rect.bottom() for rect in toolbar)
            assert max(rect.bottom() for rect in toolbar) < bounds(splitter).top()

            left_numbers = window.findChild(QWidget, "coordination:left:line-numbers")
            right_numbers = window.findChild(QWidget, "coordination:right:line-numbers")
            for numbers, editor in ((left_numbers, left), (right_numbers, right)):
                assert numbers is not None and numbers.isVisible()
                assert numbers.width() == editor.fontMetrics().horizontalAdvance("99") + 15
                assert bounds(numbers).right() + 1 == bounds(editor.viewport()).left()
                assert bounds(numbers).top() == bounds(editor.viewport()).top()
                assert editor.document().documentMargin() == 0
            assert left.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            assert gutter.width() == 46
            assert 0 <= bounds(gutter).left() - bounds(left.viewport()).right() - 1 <= 2
            assert 0 <= bounds(right_numbers).left() - bounds(gutter).right() - 1 <= 2

            assert all(buttons[name].isEnabled() for name in ("previous", "next", "copy-left", "copy-right"))
            for side in ("left", "right"):
                assert buttons[f"{side}:open"].isEnabled() and buttons[f"{side}:save-as"].isEnabled()
                assert not buttons[f"{side}:save"].isEnabled() and not buttons[f"{side}:undo"].isEnabled()

            buttons["next"].click()
            wait_for(lambda: status.text() == "Change 2 of 2", "Next did not select the second change")
            buttons["previous"].click()
            wait_for(lambda: status.text() == "Change 1 of 2", "Previous did not select the first change")

            buttons["copy-left"].click()
            wait_for(
                lambda: left.toPlainText() == left_text.replace("left start", "right start")
                and buttons["left:undo"].isEnabled() and buttons["left:save"].isEnabled(),
                "Copy Left did not create an undoable edit in the left editor",
            )
            assert right.toPlainText() == right_text and not buttons["right:undo"].isEnabled()
            assert left_path.read_text(encoding="utf-8") == left_text
            buttons["left:undo"].click()
            wait_for(
                lambda: left.toPlainText() == left_text and not buttons["left:save"].isEnabled()
                and status.text() == "Change 1 of 2",
                "Native Undo did not restore the left pane after Copy Left",
            )

            copied_right = right_text.replace("right start", "left start")
            buttons["copy-right"].click()
            wait_for(
                lambda: right.toPlainText() == copied_right and buttons["right:undo"].isEnabled()
                and buttons["right:save"].isEnabled(),
                "Copy Right did not create an undoable edit in the right editor",
            )
            assert left.toPlainText() == left_text and not buttons["left:undo"].isEnabled()
            buttons["right:save-as"].click()
            wait_for(
                lambda: right_filename.text() == f"Right · {saved_path.name}"
                and not buttons["right:save"].isEnabled(),
                "Save As did not make the new file the right pane's clean baseline",
            )
            assert save_requests == [("Save right file", right_path.resolve())]
            assert saved_path.read_bytes() == BOM_UTF8 + copied_right.replace("\n", "\r\n").encode()
            assert buttons["right:undo"].isEnabled()

            buttons["right:undo"].click()
            wait_for(
                lambda: right.toPlainText() == right_text and buttons["right:save"].isEnabled(),
                "Undo did not restore the right buffer and mark the saved copy dirty",
            )
            buttons["right:save"].click()
            wait_for(lambda: not buttons["right:save"].isEnabled(), "Save did not clear the right pane's dirty state")
            assert saved_path.read_bytes() == right_bytes
            assert right_path.read_bytes() == right_bytes
            assert left_path.read_text(encoding="utf-8") == left_text
        finally:
            root.close()
    finally:
        runtime.close()
    assert warnings == []
