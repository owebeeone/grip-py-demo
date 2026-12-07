#@pyrolyze
"""Retained Qt editors and the display of a comparison's line changes."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from frozendict import frozendict
from PySide6.QtCore import QCoreApplication, QPoint, QPointF, QRectF, Qt, Signal, Slot
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QTextCursor,
    QTextFormat,
    QWheelEvent,
)
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QPlainTextEdit, QSplitter, QTextEdit, QWidget

from pyrolyze.api import UIElement, call_native, pyrolyze
from pyrolyze.backends.model import (
    AccessorKind,
    ChildPolicy,
    EventPayloadPolicy,
    PropMode,
    UiEventSpec,
    UiPropSpec,
    UiWidgetSpec,
)

from .documents import Document
from .model import Comparison, Hunk


_CHANGE_COLORS = {"replace": "#b97925", "insert": "#368a71", "delete": "#bb5757"}
_MARKER_HEIGHT = 2


def _change_color(kind: str, active: bool) -> QColor:
    color = QColor(_CHANGE_COLORS[kind])
    color.setAlpha(84 if active else 40)
    return color


def _line_range(hunk: Hunk, side: str) -> tuple[int, int]:
    if side == "left":
        return hunk.left_start, hunk.left_end
    return hunk.right_start, hunk.right_end


def _text_offset(text: str, position: int) -> int:
    return len(text[:position].encode("utf-16-le")) // 2


@dataclass(frozen=True, slots=True)
class _LineBoundaries:
    first: int
    edges: tuple[float, ...]
    viewport_top: int
    viewport_height: int

    def y(self, line: int) -> float:
        index = line - self.first
        last = len(self.edges) - 1
        if 0 <= index <= last:
            return self.edges[index]
        # Offscreen ends only guide a clipped connector back toward the viewport.
        if index < 0:
            step = self.edges[1] - self.edges[0]
            return self.edges[0] - min(-index * step, self.viewport_height)
        step = self.edges[last] - self.edges[last - 1]
        return self.edges[last] + min((index - last) * step, self.viewport_height)

    def marker_bounds(self, line: int) -> tuple[float, float]:
        boundary = self.y(line)
        top = boundary - _MARKER_HEIGHT / 2
        bottom = self.viewport_top + self.viewport_height
        if self.viewport_top <= boundary <= bottom:
            top = max(self.viewport_top, min(top, bottom - _MARKER_HEIGHT))
        return top, top + _MARKER_HEIGHT

    def change_bounds(self, start: int, end: int) -> tuple[float, float]:
        if start == end:
            return self.marker_bounds(start)
        return self.y(start), self.y(end)


class _LineNumbers(QWidget):
    def __init__(self, editor: _Editor) -> None:
        super().__init__(editor)
        self._editor = editor

    def paintEvent(self, event) -> None:
        editor = self._editor
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.palette().color(QPalette.ColorRole.AlternateBase))
        painter.setPen(self.palette().color(QPalette.ColorRole.Text))
        painter.setFont(editor.font())
        for number, top, height in editor.visible_blocks():
            if top >= event.rect().bottom() + 1:
                break
            color = editor.line_highlight(number)
            if color is not None:
                line = QRectF(0, top, self.width(), height)
                painter.fillRect(line, self.palette().color(QPalette.ColorRole.Base))
                painter.fillRect(line, color)
            painter.drawText(
                0, round(top), self.width() - 7, round(height),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(number + 1),
            )
        editor.paint_markers(painter, self, base=self.palette().color(QPalette.ColorRole.Base))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            position = self._editor.viewport().mapFromGlobal(event.globalPosition())
            change = self._editor.change_at(position.y())
            if change is not None:
                self._editor.change_clicked.emit(change)
            event.accept()
            return
        super().mousePressEvent(event)


class _Editor(QPlainTextEdit):
    viewport_changed = Signal()
    change_clicked = Signal(int)
    undo_availability_changed = Signal(int, bool)

    def __init__(self, side: str) -> None:
        super().__init__()
        self._numbers = _LineNumbers(self)
        self._numbers.setObjectName(f"compare:{side}:line-numbers")
        self.setObjectName(f"compare:{side}:editor")
        self.setAccessibleName(f"{side.title()} file editor")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        if side == "left":
            # Keep the shared vertical scrollbar at the outside edge.
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setMinimumWidth(160)
        self.generation: int | None = None
        self.text = ""
        self._highlight_ranges: tuple[tuple[int, int, str, bool], ...] = ()
        self._highlight_ends: tuple[int, ...] = ()
        self._highlight_window: tuple[int, int] | None = None
        self._marker_lines: tuple[tuple[int, int], ...] = ()
        self._change_press: tuple[int, QPointF] | None = None
        self.blockCountChanged.connect(self._position_numbers)
        self.updateRequest.connect(self._viewport_updated)
        self.undoAvailable.connect(self._publish_undo_available, Qt.ConnectionType.QueuedConnection)
        self._position_numbers()

    def _position_numbers(self) -> None:
        digits = max(2, len(str(self.blockCount())))
        width = self.fontMetrics().horizontalAdvance("9" * digits) + 15
        self.setViewportMargins(width, 0, 0, 0)
        contents = self.contentsRect()
        self._numbers.setGeometry(contents.left(), contents.top(), width, self.viewport().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_numbers()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._marker_lines:
            viewport = self.viewport()
            painter = QPainter(viewport)
            self.paint_markers(painter, viewport)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._change_press = None
        if event.button() == Qt.MouseButton.LeftButton:
            change = self.change_at(event.position().y())
            if change is not None:
                self._change_press = (change, event.position())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        press, self._change_press = self._change_press, None
        super().mouseReleaseEvent(event)
        if press is None or event.button() != Qt.MouseButton.LeftButton or self.textCursor().hasSelection():
            return
        change, position = press
        distance = (event.position() - position).manhattanLength()
        if distance < QApplication.startDragDistance() and self.change_at(event.position().y()) == change:
            self.change_clicked.emit(change)

    def _viewport_updated(self) -> None:
        self._numbers.update()
        self._refresh_highlights()
        self.viewport_changed.emit()

    @Slot(bool)
    def _publish_undo_available(self, _available: bool) -> None:
        if self.generation is not None:
            self.undo_availability_changed.emit(self.generation, self.document().isUndoAvailable())

    def apply_document(self, document: Document) -> None:
        before, after = self.text, document.text
        if document.generation != self.generation:
            self.generation = document.generation
            self.text = after
            self.setPlainText(after)
            self._highlight_window = None
        elif before != after:
            self.text = after
            self._replace_text(before, after)
            self._highlight_window = None

    def _replace_text(self, before: str, after: str) -> None:
        start = 0
        common_limit = min(len(before), len(after))
        while start < common_limit and before[start] == after[start]:
            start += 1
        old_end, new_end = len(before), len(after)
        while old_end > start and new_end > start and before[old_end - 1] == after[new_end - 1]:
            old_end -= 1
            new_end -= 1

        vertical, horizontal = self.verticalScrollBar(), self.horizontalScrollBar()
        row, column = vertical.value(), horizontal.value()
        cursor = QTextCursor(self.document())
        cursor.setPosition(_text_offset(before, start))
        cursor.setPosition(_text_offset(before, old_end), QTextCursor.MoveMode.KeepAnchor)
        cursor.beginEditBlock()
        cursor.insertText(after[start:new_end])
        cursor.endEditBlock()
        vertical.setValue(row)
        horizontal.setValue(column)

    def set_hunks(self, hunks: tuple[Hunk, ...], side: str, active: int | None) -> None:
        ranges = tuple(
            (*_line_range(hunk, side), hunk.kind, index == active)
            for index, hunk in enumerate(hunks)
        )
        if ranges != self._highlight_ranges:
            self._highlight_ranges = ranges
            self._highlight_ends = tuple(end for _, end, _, _ in ranges)
            self._marker_lines = tuple(
                (start, index) for index, (start, end, _, _) in enumerate(ranges) if start == end
            )
            self._highlight_window = None
            self._numbers.update()
            self.viewport().update()
        self._refresh_highlights()

    def _highlight_index(self, number: int) -> int | None:
        index = bisect_right(self._highlight_ends, number)
        if index < len(self._highlight_ranges) and self._highlight_ranges[index][0] <= number:
            return index
        return None

    def line_highlight(self, number: int) -> QColor | None:
        index = self._highlight_index(number)
        if index is None:
            return None
        _, _, kind, active = self._highlight_ranges[index]
        return _change_color(kind, active)

    def _refresh_highlights(self) -> None:
        first = self.firstVisibleBlock().blockNumber()
        bottom = max(0, self.viewport().height() - 1)
        last = self.cursorForPosition(QPoint(0, bottom)).blockNumber() + 1
        window = (first, last)
        if window == self._highlight_window:
            return
        self._highlight_window = window
        selections = []
        index = bisect_right(self._highlight_ends, first)
        while index < len(self._highlight_ranges):
            start, end, kind, active = self._highlight_ranges[index]
            if start >= last:
                break
            color = _change_color(kind, active)
            for line in range(max(start, first), min(end, last, self.blockCount())):
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(self.document().findBlockByNumber(line))
                selection.format.setBackground(color)
                selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                selections.append(selection)
            index += 1
        self.setExtraSelections(selections)

    def visible_blocks(self) -> Iterator[tuple[int, float, float]]:
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        viewport_height = self.viewport().height()
        while block.isValid():
            height = self.blockBoundingRect(block).height()
            yield block.blockNumber(), top, height
            top += height
            if top >= viewport_height:
                break
            block = block.next()

    def visible_line_at(self, y: float) -> int | None:
        if 0 <= y < self.viewport().height():
            for number, top, height in self.visible_blocks():
                if top <= y < top + height:
                    return number
        return None

    def change_at(self, y: float) -> int | None:
        viewport = self.viewport()
        if not 0 <= y < viewport.height():
            return None
        for index, top, bottom in self._marker_bands(viewport):
            if top <= y < bottom:
                return index
        line = self.visible_line_at(y)
        return self._highlight_index(line) if line is not None else None

    def line_boundaries(self, relative_to: QWidget) -> _LineBoundaries:
        blocks = self.visible_blocks()
        first, top, height = next(blocks)
        window = self.window()
        offset = self.viewport().mapTo(window, QPoint()).y() - relative_to.mapTo(window, QPoint()).y()
        edges = [top + offset, top + height + offset]
        for _, top, height in blocks:
            edges.append(top + height + offset)
        return _LineBoundaries(first, tuple(edges), offset, self.viewport().height())

    def _marker_bands(self, relative_to: QWidget) -> Iterator[tuple[int, float, float]]:
        if not self._marker_lines:
            return
        bounds = self.line_boundaries(relative_to)
        last = bounds.first + len(bounds.edges) - 1
        marker = bisect_left(self._marker_lines, (bounds.first, -1))
        while marker < len(self._marker_lines):
            line, index = self._marker_lines[marker]
            if line > last:
                break
            top, bottom = bounds.marker_bounds(line)
            if top < bounds.viewport_top + bounds.viewport_height and bottom > bounds.viewport_top:
                yield index, top, bottom
            marker += 1

    def paint_markers(self, painter: QPainter, surface: QWidget, *, base: QColor | None = None) -> None:
        for index, top, bottom in self._marker_bands(surface):
            _, _, kind, active = self._highlight_ranges[index]
            band = QRectF(0, top, surface.width(), bottom - top)
            if base is not None:
                painter.fillRect(band, base)
            painter.fillRect(band, _change_color(kind, active))

    def scroll_to_block(self, number: int, *, preceding_lines: int = 0) -> None:
        number = min(max(0, number), self.blockCount() - 1)
        block = self.document().findBlockByNumber(number)
        # The scrollbar counts visual lines, which can differ from text blocks.
        self.verticalScrollBar().setValue(block.firstLineNumber() - preceding_lines)


class _Connectors(QWidget):
    change_selected = Signal(object)

    def __init__(self, left: _Editor, right: _Editor) -> None:
        super().__init__()
        self.setObjectName("compare:gutter")
        self.setFixedWidth(46)
        self.left, self.right = left, right
        self.hunks: tuple[Hunk, ...] = ()
        self.active: int | None = None

    def _paths(self) -> Iterator[tuple[int, Hunk, QPainterPath]]:
        if not self.hunks:
            return
        width, height = self.width(), self.height()
        left = self.left.line_boundaries(self)
        right = self.right.line_boundaries(self)
        for index, hunk in enumerate(self.hunks):
            lt, lb = left.change_bounds(hunk.left_start, hunk.left_end)
            rt, rb = right.change_bounds(hunk.right_start, hunk.right_end)
            if max(lb, rb) < 0:
                continue
            if min(lt, rt) > height:
                break
            path = QPainterPath(QPointF(0, lt))
            path.cubicTo(width / 2, lt, width / 2, rt, width, rt)
            path.lineTo(width, rb)
            path.cubicTo(width / 2, rb, width / 2, lb, 0, lb)
            path.closeSubpath()
            yield index, hunk, path

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.palette().color(QPalette.ColorRole.Window))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        base = self.palette().color(QPalette.ColorRole.Base)
        for index, hunk, path in self._paths():
            painter.fillPath(path, base)
            painter.fillPath(path, _change_color(hunk.kind, index == self.active))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            for index, hunk, path in reversed(list(self._paths())):
                if path.contains(event.position()):
                    event.accept()
                    self.change_selected.emit((index, hunk))
                    return
        super().mousePressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        position = event.globalPosition()
        for pane in (self.left, self.right):
            viewport = pane.viewport()
            forwarded = QWheelEvent(
                viewport.mapFromGlobal(position), position,
                event.pixelDelta(), event.angleDelta(),
                event.buttons(), event.modifiers(), event.phase(), event.inverted(),
                event.source(), event.pointingDevice(),
            )
            forwarded.setTimestamp(event.timestamp())
            forwarded.setAccepted(False)
            QCoreApplication.sendEvent(viewport, forwarded)
            if forwarded.isAccepted():
                event.accept()
                return
        super().wheelEvent(event)


class CompareEditors(QWidget):
    """A pair of native editors with one declarative comparison input."""

    edited = Signal(object)
    change_selected = Signal(object)
    undo_available = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._panes = {side: _Editor(side) for side in ("left", "right")}
        self._gutter = _Connectors(self._panes["left"], self._panes["right"])
        self._gutter.change_selected.connect(self.change_selected.emit)
        self._comparison: Comparison | None = None
        self._ends: dict[str, tuple[int, ...]] = {}
        self._applying = False
        self._linking = False

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setObjectName("compare:splitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(0)
        splitter.addWidget(self._panes["left"])
        splitter.addWidget(self._gutter)
        splitter.addWidget(self._panes["right"])
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(2, 1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)

        for side, pane in self._panes.items():
            pane.textChanged.connect(lambda side=side: self._text_edited(side))
            pane.change_clicked.connect(self._select_pane_change)
            pane.undo_availability_changed.connect(
                lambda generation, available, side=side: self.undo_available.emit((side, generation, available)),
            )
            pane.verticalScrollBar().valueChanged.connect(lambda _value, side=side: self._scroll_from(side))
            pane.viewport_changed.connect(self._gutter.update)

    def set_comparison(self, comparison: Comparison) -> None:
        previous = self._comparison
        self._comparison = comparison
        self._applying = True
        try:
            self._ends = {
                side: tuple(_line_range(hunk, side)[1] for hunk in comparison.hunks)
                for side in self._panes
            }
            for side, document in (("left", comparison.left), ("right", comparison.right)):
                pane = self._panes[side]
                pane.apply_document(document)
                pane.set_hunks(comparison.hunks, side, comparison.active)
            if previous is not None and comparison.navigation != previous.navigation:
                self._focus_active_hunk(comparison)
            self._gutter.hunks, self._gutter.active = comparison.hunks, comparison.active
            self._gutter.update()
        finally:
            self._applying = False

    def _focus_active_hunk(self, comparison: Comparison) -> None:
        active = comparison.active
        if active is None or not 0 <= active < len(comparison.hunks):
            return
        hunk = comparison.hunks[active]
        for side, pane in self._panes.items():
            line, _ = _line_range(hunk, side)
            pane.scroll_to_block(line, preceding_lines=pane.verticalScrollBar().pageStep() // 3)

    def _text_edited(self, side: str) -> None:
        if self._applying:
            return
        pane = self._panes[side]
        if pane.generation is not None:
            # QTextDocument stores LF as a paragraph separator. Raw text keeps NBSP.
            pane.text = pane.document().toRawText().replace("\u2029", "\n")
            self.edited.emit((side, pane.generation, pane.text))

    def _select_pane_change(self, index: int) -> None:
        if self._applying or self._comparison is None:
            return
        hunks = self._comparison.hunks
        if 0 <= index < len(hunks):
            self.change_selected.emit((index, hunks[index]))

    def _scroll_from(self, side: str) -> None:
        if self._applying or self._linking or self._comparison is None:
            return
        hunks = self._comparison.hunks
        other = "right" if side == "left" else "left"
        line = self._panes[side].firstVisibleBlock().blockNumber()
        index = bisect_right(self._ends[side], line)
        if index < len(hunks):
            hunk = hunks[index]
            start, end = _line_range(hunk, side)
            other_start, other_end = _line_range(hunk, other)
            mapped = other_start + line - start
            if start <= line:
                mapped = other_start + (line - start) * (other_end - other_start) // (end - start)
        elif hunks:
            _, end = _line_range(hunks[-1], side)
            _, other_end = _line_range(hunks[-1], other)
            mapped = line + other_end - end
        else:
            mapped = line
        self._linking = True
        try:
            self._panes[other].scroll_to_block(mapped)
        finally:
            self._linking = False


_KIND = "FileCompareEditors"
WIDGET_SPECS = {
    _KIND: UiWidgetSpec(
        kind=_KIND,
        mounted_type_name=f"{__name__}.CompareEditors",
        constructor_params=frozendict(),
        props=frozendict(comparison=UiPropSpec(
            "comparison", None, PropMode.CREATE_UPDATE,
            setter_kind=AccessorKind.METHOD, setter_name="set_comparison",
        )),
        methods=frozendict(),
        child_policy=ChildPolicy.NONE,
        events=frozendict(
            on_edited=UiEventSpec("on_edited", "edited", EventPayloadPolicy.FIRST_ARG),
            on_selected=UiEventSpec("on_selected", "change_selected", EventPayloadPolicy.FIRST_ARG),
            on_undo_available=UiEventSpec("on_undo_available", "undo_available", EventPayloadPolicy.FIRST_ARG),
        ),
    ),
}


@pyrolyze
def compare_editors(
    comparison: Comparison,
    on_edited: Callable[[tuple[str, int, str]], None],
    on_selected: Callable[[tuple[int, Hunk]], None],
    on_undo_available: Callable[[tuple[str, int, bool]], None],
) -> None:
    call_native(UIElement)(
        kind=_KIND,
        props={
            "comparison": comparison,
            "on_edited": on_edited,
            "on_selected": on_selected,
            "on_undo_available": on_undo_available,
        },
    )
