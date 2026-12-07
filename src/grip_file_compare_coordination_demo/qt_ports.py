"""Native integration for generated editors and the generated gutter label."""

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFontDatabase, QImage, QPainter, QPainterPath, QPalette, QPixmap, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPlainTextEdit, QTextEdit
from pyrolyze_qt6.native_host import QtUiPoster

from .model import (
    COMPARISON, PANE_COMMAND, PANE_DOCUMENT, PANE_SCROLL_TARGET, Comparison, CoordinationRuntime,
    Hunk, PaneCommand, Side, Viewport, line_range,
)


GUTTER_WIDTH = 46
_MARKER_HEIGHT = 2
_COLORS = {"replace": "#b97925", "insert": "#368a71", "delete": "#bb5757"}


def _color(kind: str, active: bool) -> QColor:
    tint = QColor(_COLORS[kind])
    tint.setAlpha(84 if active else 40)
    return tint


def _viewport(editor: QPlainTextEdit) -> Viewport:
    block = editor.firstVisibleBlock()
    first = block.blockNumber()
    height = editor.viewport().height()
    edges = [editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top()]
    layout = block.layout()
    line_height = layout.lineAt(0).height() if layout.lineCount() else editor.fontMetrics().lineSpacing()
    while block.isValid():
        edges.append(edges[-1] + editor.blockBoundingRect(block).height())
        if edges[-1] >= height:
            break
        block = block.next()
    scrollbar = editor.verticalScrollBar()
    return Viewport(first, tuple(edges), height, scrollbar.value(), scrollbar.maximum(), max(1.0, line_height))


def _change_bounds(viewport: Viewport, start: int, end: int) -> tuple[float, float]:
    boundary = viewport.y(start)
    if start != end:
        return boundary, viewport.y(end)
    top = boundary - _MARKER_HEIGHT / 2
    if 0 <= boundary <= viewport.height:
        top = max(0, min(top, viewport.height - _MARKER_HEIGHT))
    return top, top + _MARKER_HEIGHT


def _text(editor: QPlainTextEdit) -> str:
    return editor.document().toRawText().replace("\u2029", "\n")


def _text_offset(text: str, index: int) -> int:
    return len(text[:index].encode("utf-16-le")) // 2


def _replace_text(editor: QPlainTextEdit, before: str, after: str) -> None:
    # Preserve Qt's undo history by changing only the differing span.
    start = 0
    limit = min(len(before), len(after))
    while start < limit and before[start] == after[start]:
        start += 1
    old_end, new_end = len(before), len(after)
    while old_end > start and new_end > start and before[old_end - 1] == after[new_end - 1]:
        old_end -= 1
        new_end -= 1

    vertical, horizontal = editor.verticalScrollBar(), editor.horizontalScrollBar()
    row, column = vertical.value(), horizontal.value()
    cursor = QTextCursor(editor.document())
    cursor.setPosition(_text_offset(before, start))
    cursor.setPosition(_text_offset(before, old_end), QTextCursor.MoveMode.KeepAnchor)
    cursor.beginEditBlock()
    cursor.insertText(after[start:new_end])
    cursor.endEditBlock()
    vertical.setValue(row)
    horizontal.setValue(column)


class EditorPort(QObject):
    """Bind one stock editor to the observations and commands of its own pane."""

    def __init__(self, runtime: CoordinationRuntime, side: Side, poster: QtUiPoster) -> None:
        super().__init__()
        self.runtime = runtime
        self.side = side
        self.poster = poster
        self.editor: QPlainTextEdit | None = None
        self.numbers: QLabel | None = None
        self.generation: int | None = None
        context = runtime.panes[side]
        self.document = runtime.grok.query(PANE_DOCUMENT, context)
        self.commands = runtime.grok.query(PANE_COMMAND, context)
        self.scroll_target = runtime.grok.query(PANE_SCROLL_TARGET, context)
        self.comparison = runtime.grok.query(COMPARISON, context)
        self._unsubscribe = []
        self._markers: list[QLabel] = []
        self._number_width = 0
        self._highlights = None
        self._decoration = None
        self._decoration_pending = False
        self._change_press: tuple[QPointF, tuple[int, Hunk]] | None = None
        self._command = 0
        self._syncing = False
        self._applying_document = False
        self._applying_target = False

    def mount(self, editor: QPlainTextEdit) -> None:
        document = self.document.get()
        # Qt can emit textChanged during document setup. Publish only once the
        # editor has its initial buffer.
        editor.setFrameShape(QFrame.Shape.NoFrame)
        editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        editor.document().setDocumentMargin(0)
        if self.side == "left":
            editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setPlainText(document.text)
        self.generation = document.generation
        self.numbers = QLabel(editor)
        self.numbers.setObjectName(f"coordination:{self.side}:line-numbers")
        self.numbers.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.numbers.installEventFilter(self)
        self.numbers.show()
        self._number_width = 0
        self._decoration = None
        self._highlights = None
        self.editor = editor
        self._position_numbers()
        self.runtime.rebase_scroll(self.side, editor.verticalScrollBar().value())
        editor.installEventFilter(self)
        editor.viewport().installEventFilter(self)
        # Qt supplies these signals, but the generated editor has no viewport hook.
        editor.updateRequest.connect(self._layout_updated)
        editor.verticalScrollBar().valueChanged.connect(self._scrolled)
        editor.verticalScrollBar().rangeChanged.connect(self._layout_updated)
        self._unsubscribe = [
            self.document.subscribe(lambda _value: self.poster.post(self._apply_document)),
            self.comparison.subscribe(lambda _value: self._schedule_decoration()),
            self.commands.subscribe(lambda value: self.poster.post(lambda: self._apply_command(value))),
            self.scroll_target.subscribe(lambda _value: self.poster.post(self._apply_scroll_target)),
        ]
        self.undo_available(False)
        self._layout_updated()

    def unmount(self, editor: QPlainTextEdit) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._unsubscribe.clear()
        editor.removeEventFilter(self)
        editor.viewport().removeEventFilter(self)
        editor.updateRequest.disconnect(self._layout_updated)
        editor.verticalScrollBar().valueChanged.disconnect(self._scrolled)
        editor.verticalScrollBar().rangeChanged.disconnect(self._layout_updated)
        self.numbers.removeEventFilter(self)
        self.numbers.hide()
        self.numbers.deleteLater()
        for marker in self._markers:
            marker.hide()
            marker.deleteLater()
        self._markers.clear()
        self.numbers = None
        self.generation = None
        self.editor = None

    def edited(self) -> None:
        if self.editor is not None and not self._applying_document:
            self.runtime.observe_text(self.side, self.generation, _text(self.editor))

    def undo_available(self, _available: bool) -> None:
        if self.editor is not None and not self._applying_document:
            available = self.editor.document().isUndoAvailable()
            self.runtime.observe_undo(self.side, self.generation, available)

    def _apply_document(self) -> None:
        editor = self.editor
        if editor is None:
            return
        document = self.document.get()
        # A queued pane projection can lag a keystroke already recorded by the
        # document atom. Applying that older snapshot would overwrite the edit.
        if document != self.runtime.files.document(self.side):
            return
        changed_file = document.generation != self.generation
        before = _text(editor)
        if not changed_file and before == document.text:
            return
        self._applying_document = True
        self.generation = document.generation
        try:
            if changed_file:
                editor.setPlainText(document.text)
            else:
                _replace_text(editor, before, document.text)
        finally:
            self._applying_document = False
        self._highlights = None
        self.runtime.rebase_scroll(self.side, editor.verticalScrollBar().value())
        self.undo_available(False)
        self._layout_updated()

    def _layout_updated(self, *_args) -> None:
        if self.editor is not None and not self._applying_document:
            self.runtime.observe_viewport(self.side, _viewport(self.editor), user_scroll=False)
            self._schedule_decoration()

    def _scrolled(self, value: int) -> None:
        if self.editor is not None and not self._applying_document:
            if not self._applying_target and not self._syncing:
                self.runtime.rebase_scroll(self.side, value)
            self.runtime.observe_viewport(self.side, _viewport(self.editor), user_scroll=not self._syncing)
            self._schedule_decoration()

    def _apply_command(self, command: PaneCommand | None) -> None:
        editor = self.editor
        if editor is None or command is None or command.revision <= self._command:
            return
        self._command = command.revision
        if command.generation != self.generation:
            return
        if command.line is None:
            editor.undo()
            return
        block = editor.document().findBlockByNumber(max(0, min(command.line, editor.blockCount() - 1)))
        scrollbar = editor.verticalScrollBar()
        self._syncing = True
        try:
            scrollbar.setValue(block.firstLineNumber())
        finally:
            self._syncing = False
        self.runtime.rebase_scroll(self.side, scrollbar.value())

    def _apply_scroll_target(self) -> None:
        editor = self.editor
        if editor is None:
            return
        # Read the atom on delivery so a later direct or mirrored scroll wins.
        target = self.runtime.scroll_target(self.side)
        self._applying_target = True
        try:
            editor.verticalScrollBar().setValue(round(target))
        finally:
            self._applying_target = False

    def _position_numbers(self) -> None:
        editor = self.editor
        digits = max(2, len(str(editor.blockCount())))
        width = editor.fontMetrics().horizontalAdvance("9" * digits) + 15
        if width != self._number_width:
            self._number_width = width
            editor.setViewportMargins(width, 0, 0, 0)
        viewport = editor.viewport()
        self.numbers.setGeometry(editor.contentsRect().left(), viewport.y(), width, viewport.height())

    def _schedule_decoration(self) -> None:
        if not self._decoration_pending:
            self._decoration_pending = True
            self.poster.post(self._decorate)

    def _decorate(self) -> None:
        self._decoration_pending = False
        editor = self.editor
        comparison = self.comparison.get()
        if editor is None or comparison is None:
            return
        self._position_numbers()
        viewport = _viewport(editor)
        highlights = (comparison.hunks, comparison.active, viewport.first, len(viewport.edges))
        decoration = (highlights, viewport.edges, editor.viewport().size(), editor.palette().cacheKey(), editor.font().key())
        if decoration != self._decoration:
            self._decoration = decoration
            self._paint_numbers_and_markers(comparison, viewport)
        if highlights == self._highlights:
            return
        self._highlights = highlights
        selections = []
        for index, hunk in enumerate(comparison.hunks):
            start, end = line_range(hunk, self.side)
            for line in range(max(start, viewport.first), min(end, viewport.first + len(viewport.edges) - 1)):
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(editor.document().findBlockByNumber(line))
                selection.format.setBackground(_color(hunk.kind, index == comparison.active))
                selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                selections.append(selection)
        editor.setExtraSelections(selections)

    def _paint_numbers_and_markers(self, comparison: Comparison, viewport: Viewport) -> None:
        editor = self.editor
        label = self.numbers
        if label.width() <= 0 or label.height() <= 0:
            return
        palette = editor.palette()
        base = palette.color(QPalette.ColorRole.Base)
        numbers = QPixmap(label.size())
        numbers.fill(palette.color(QPalette.ColorRole.AlternateBase))
        painter = QPainter(numbers)
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.setFont(editor.font())
        markers = []
        for index, hunk in enumerate(comparison.hunks):
            start, end = line_range(hunk, self.side)
            top, bottom = _change_bounds(viewport, start, end)
            if bottom <= 0 or top >= viewport.height:
                continue
            color = _color(hunk.kind, index == comparison.active)
            if start == end:
                top = round(top)
                bottom = top + _MARKER_HEIGHT
                markers.append((top, color))
            band = QRectF(0, top, label.width(), bottom - top)
            painter.fillRect(band, base)
            painter.fillRect(band, color)
        for index, (top, bottom) in enumerate(zip(viewport.edges, viewport.edges[1:])):
            painter.drawText(
                0, round(top), label.width() - 7, round(bottom - top),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(viewport.first + index + 1),
            )
        painter.end()
        label.setPixmap(numbers)

        # A stock label can draw the empty-side band without replacing the
        # editor's paint method or interfering with native clicks and drags.
        native_viewport = editor.viewport()
        for index, (top, color) in enumerate(markers):
            if index == len(self._markers):
                marker = QLabel(native_viewport)
                marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                self._markers.append(marker)
            marker = self._markers[index]
            marker.setGeometry(0, top, native_viewport.width(), _MARKER_HEIGHT)
            tint = QPixmap(marker.size())
            tint.fill(color)
            marker.setPixmap(tint)
            marker.show()
        for marker in self._markers[len(markers):]:
            marker.hide()

    def eventFilter(self, watched, event) -> bool:
        editor = self.editor
        if editor is None:
            return False
        event_type = event.type()
        if watched is editor and event_type in (
            QEvent.Type.Resize, QEvent.Type.FontChange, QEvent.Type.PaletteChange,
        ):
            self._schedule_decoration()
        if watched is self.numbers and event_type == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                change = self._change_at(event.position().y())
                if change is not None:
                    self.runtime.select(*change, self.side)
                return True
        if watched is editor.viewport() and event_type == QEvent.Type.MouseButtonPress:
            self._change_press = None
            if event.button() == Qt.MouseButton.LeftButton:
                change = self._change_at(event.position().y())
                if change is not None:
                    self._change_press = (event.position(), change)
        if watched is editor.viewport() and event_type == QEvent.Type.MouseButtonRelease:
            press, self._change_press = self._change_press, None
            if press is not None and event.button() == Qt.MouseButton.LeftButton:
                position, change = press
                distance = (event.position() - position).manhattanLength()
                if distance < QApplication.startDragDistance() and not editor.textCursor().hasSelection():
                    if self._change_at(event.position().y()) == change:
                        self.runtime.select(*change, self.side)
        return False

    def _change_at(self, y: float) -> tuple[int, Hunk] | None:
        comparison = self.comparison.get()
        geometry = _viewport(self.editor)
        # A narrow marker can overlap a row highlight, so it gets first pick.
        for index, hunk in enumerate(comparison.hunks):
            start, end = line_range(hunk, self.side)
            if start == end:
                top, _bottom = _change_bounds(geometry, start, end)
                if round(top) <= y < round(top) + _MARKER_HEIGHT:
                    return index, hunk
        for index, hunk in enumerate(comparison.hunks):
            start, end = line_range(hunk, self.side)
            if start != end and geometry.y(start) <= y < geometry.y(end):
                return index, hunk
        return None


def connector_paths(comparison: Comparison):
    left, right = comparison.left, comparison.right
    if left is None or right is None:
        return
    width = GUTTER_WIDTH
    for index, hunk in enumerate(comparison.hunks):
        left_top, left_bottom = _change_bounds(left, hunk.left_start, hunk.left_end)
        right_top, right_bottom = _change_bounds(right, hunk.right_start, hunk.right_end)
        if max(left_bottom, right_bottom) < 0 or min(left_top, right_top) > max(left.height, right.height):
            continue
        path = QPainterPath(QPointF(0, left_top))
        path.cubicTo(width / 2, left_top, width / 2, right_top, width, right_top)
        path.lineTo(width, right_bottom)
        path.cubicTo(width / 2, right_bottom, width / 2, left_bottom, 0, left_bottom)
        path.closeSubpath()
        yield index, hunk, path


def gutter_pixmap(comparison: Comparison) -> QPixmap:
    height = max((pane.height for pane in (comparison.left, comparison.right) if pane is not None), default=1)
    image = QImage(GUTTER_WIDTH, max(1, height), QImage.Format.Format_ARGB32_Premultiplied)
    palette = QApplication.palette()
    base = palette.color(QPalette.ColorRole.Base)
    image.fill(palette.color(QPalette.ColorRole.Window))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for index, hunk, path in connector_paths(comparison):
        painter.fillPath(path, base)
        painter.fillPath(path, _color(hunk.kind, index == comparison.active))
    painter.end()
    return QPixmap.fromImage(image)


class GutterPort(QObject):
    """Publish interactions with a stock QLabel through GRIP."""

    def __init__(self, runtime: CoordinationRuntime) -> None:
        super().__init__()
        self.runtime = runtime
        self.comparison = runtime.grok.query(COMPARISON, runtime.context)

    def mount(self, label: QLabel) -> None:
        label.installEventFilter(self)

    def unmount(self, label: QLabel) -> None:
        label.removeEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Wheel:
            self.runtime.gutter_scroll(
                lines=-event.angleDelta().y() * QApplication.wheelScrollLines() / 120,
                pixels=-event.pixelDelta().y(),
            )
            event.accept()
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            for index, hunk, path in reversed(list(connector_paths(self.comparison.get()))):
                if path.contains(event.position()):
                    self.runtime.select(index, hunk)
                    return True
        return False
