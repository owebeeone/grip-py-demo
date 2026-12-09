"""AppKit pieces the generated catalog does not provide.

The authored view mounts the catalog's ``code_view`` and a plain ``view`` for
the gutter, then hands their native objects to :class:`CompareSurface` through
``on_mount``. The surface adds what the Qt demo draws in its custom widgets:

- a separate undo history per editor, with availability reported to the model,
- a line-number ruler on each editor that repeats the change bands,
- curved connectors between corresponding changes in the gutter, drawn into
  a Core Animation sublayer so the engine's child placement never touches
  them, and selectable with a click.

It also holds the file dialogs and alerts, as module functions a test can
replace.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import weakref

import AppKit
from Foundation import NSNotificationCenter, NSObject

from grip_file_compare_demo.model import FileCompareRuntime, Hunk, Side

GUTTER_WIDTH = 46.0
RULER_WIDTH = 40.0
CHANGE_COLORS = {"replace": "#b97925", "insert": "#368a71", "delete": "#bb5757"}
_ACTIVE_ALPHA, _INACTIVE_ALPHA = 84, 40


def change_color(kind: str, active: bool) -> str:
    """The ``#RRGGBBAA`` band color of a change, stronger when it is selected."""
    return f"{CHANGE_COLORS[kind]}{_ACTIVE_ALPHA if active else _INACTIVE_ALPHA:02x}"


def _ns_color(text: str) -> AppKit.NSColor:
    digits = text.lstrip("#")
    parts = [int(digits[i:i + 2], 16) / 255 for i in range(0, len(digits), 2)]
    if len(parts) == 3:
        parts.append(1.0)
    return AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(*parts)


def line_range(hunk: Hunk, side: Side) -> tuple[int, int]:
    if side == "left":
        return hunk.left_start, hunk.left_end
    return hunk.right_start, hunk.right_end


# -- text geometry ---------------------------------------------------------


def _utf16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def line_starts(text_view: AppKit.NSTextView) -> list[int]:
    """The UTF-16 offset where each line of ``text_view`` starts."""
    starts, offset = [0], 0
    for line in str(text_view.string()).split("\n")[:-1]:
        offset += _utf16(line) + 1
        starts.append(offset)
    return starts


def line_top(text_view: AppKit.NSTextView, line: int, starts: list[int]) -> float:
    """The top of ``line`` in the flipped coordinates of ``text_view``.

    A line past the end gives the bottom of the text.
    """
    layout = text_view.layoutManager()
    container = text_view.textContainer()
    inset = text_view.textContainerInset().height
    layout.ensureLayoutForTextContainer_(container)
    length = text_view.string().length()
    if 0 <= line < len(starts) and starts[line] < length:
        glyph = layout.glyphIndexForCharacterAtIndex_(starts[line])
        rect, _ = layout.lineFragmentRectForGlyphAtIndex_effectiveRange_(glyph, None)
        return rect.origin.y + inset
    extra = layout.extraLineFragmentRect()
    if 0 <= line < len(starts) and extra.size.height > 0:
        return extra.origin.y + inset
    used = layout.usedRectForTextContainer_(container)
    return used.origin.y + used.size.height + inset


def line_height(text_view: AppKit.NSTextView) -> float:
    font = text_view.font()
    return text_view.layoutManager().defaultLineHeightForFont_(font) if font is not None else 14.0


# -- small Objective-C adapters --------------------------------------------


class _Observer(NSObject):
    """Calls ``self.callback`` for each notification it observes."""

    def changed_(self, _notification):
        callback = getattr(self, "callback", None)
        if callback is not None:
            callback()

    def clicked_(self, recognizer):
        callback = getattr(self, "click", None)
        if callback is not None:
            callback(recognizer)


def _observer(callback: Callable[[], None]) -> _Observer:
    observer = _Observer.alloc().init()
    observer.callback = callback
    return observer


class _UndoResponder(AppKit.NSResponder):
    """Sits after an editor in the responder chain and gives it its own undo history.

    ``NSTextView`` asks its delegate, then its next responder, for an undo
    manager. The catalog owns the delegate, so the history comes from here.
    """

    def undoManager(self):
        return self.manager


class _LineNumberRuler(AppKit.NSRulerView):
    """Line numbers beside an editor, with the change bands repeated behind them."""

    def isFlipped(self):
        return True

    def requiredThickness(self):
        return RULER_WIDTH

    def drawHashMarksAndLabelsInRect_(self, rect):
        text_view = self.clientView()
        if text_view is None:
            return
        AppKit.NSColor.windowBackgroundColor().setFill()
        AppKit.NSBezierPath.fillRect_(self.bounds())
        starts = line_starts(text_view)
        visible = text_view.visibleRect()
        offset = self.convertPoint_fromView_((0, 0), text_view).y
        bands = getattr(self, "bands", None)
        for first, end, color in (bands() if bands is not None else ()):
            top = line_top(text_view, first, starts) + offset
            bottom = line_top(text_view, end, starts) + offset if end > first else top + 1
            if end == first:
                top -= 1
            _ns_color(color).setFill()
            AppKit.NSBezierPath.fillRect_(((0, top), (self.bounds().size.width, bottom - top)))
        font = AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(10.0, AppKit.NSFontWeightRegular)
        attributes = {
            AppKit.NSFontAttributeName: font,
            AppKit.NSForegroundColorAttributeName: AppKit.NSColor.secondaryLabelColor(),
        }
        height = line_height(text_view)
        width = self.bounds().size.width
        first = max(0, int(visible.origin.y // max(height, 1.0)) - 1)
        for number in range(first, len(starts)):
            top = line_top(text_view, number, starts)
            if top > visible.origin.y + visible.size.height:
                break
            label = AppKit.NSAttributedString.alloc().initWithString_attributes_(str(number + 1), attributes)
            size = label.size()
            label.drawAtPoint_((width - size.width - 6, top + offset + (height - size.height) / 2))


# -- per-editor native state -----------------------------------------------


class _Pane:
    """The native objects and observers attached to one mounted editor."""

    def __init__(self, surface: CompareSurface, side: Side, generation: int, scroll) -> None:
        self.side = side
        self.generation = generation
        self.scroll = scroll
        self.text_view = scroll.documentView()
        center = NSNotificationCenter.defaultCenter()
        owner = weakref.ref(surface)

        # Typing echo: the model text the view last rendered, the value it
        # last rendered, and each text the editor held since then. The
        # catalog delivers ``on_edit`` on a later turn of the run loop, so
        # these are recorded synchronously from the notification instead;
        # see ``CompareSurface.editor_value``.
        self.confirmed = str(self.text_view.string())
        self.rendered = self.confirmed
        self.emitted: list[str] = []

        def record() -> None:
            text = str(self.text_view.string())
            self.emitted.append(text)
            current = owner()
            if text != self.rendered and current is not None:
                current.text_changed(side)

        self.text_observer = _observer(record)
        center.addObserver_selector_name_object_(
            self.text_observer, "changed:", AppKit.NSTextDidChangeNotification, self.text_view)

        self.undo_manager = AppKit.NSUndoManager.alloc().init()
        self.responder = _UndoResponder.alloc().init()
        self.responder.manager = self.undo_manager
        self.responder.setNextResponder_(self.text_view.nextResponder())
        self.text_view.setNextResponder_(self.responder)

        def undo_changed() -> None:
            current = owner()
            if current is not None:
                current.publish_undo(self)

        self.undo_observer = _observer(undo_changed)
        for name in (
            AppKit.NSUndoManagerDidCloseUndoGroupNotification,
            AppKit.NSUndoManagerDidUndoChangeNotification,
            AppKit.NSUndoManagerDidRedoChangeNotification,
        ):
            center.addObserver_selector_name_object_(self.undo_observer, "changed:", name, self.undo_manager)

        self.ruler = _LineNumberRuler.alloc().initWithScrollView_orientation_(scroll, AppKit.NSVerticalRuler)
        self.ruler.setClientView_(self.text_view)
        self.ruler.setRuleThickness_(RULER_WIDTH)
        # Views no longer clip to their bounds by default (macOS 14).
        self.ruler.setClipsToBounds_(True)
        self.ruler.bands = lambda: () if owner() is None else owner().bands(side)
        scroll.setVerticalRulerView_(self.ruler)
        scroll.setHasVerticalRuler_(True)
        scroll.setRulersVisible_(True)

        def redraw() -> None:
            current = owner()
            self.ruler.setNeedsDisplay_(True)
            if current is not None:
                current.redraw_gutter()

        self.view_observer = _observer(redraw)
        center.addObserver_selector_name_object_(
            self.view_observer, "changed:", AppKit.NSViewBoundsDidChangeNotification, scroll.contentView())
        center.addObserver_selector_name_object_(
            self.view_observer, "changed:", AppKit.NSTextDidChangeNotification, self.text_view)
        self.text_view.setPostsFrameChangedNotifications_(True)
        center.addObserver_selector_name_object_(
            self.view_observer, "changed:", AppKit.NSViewFrameDidChangeNotification, self.text_view)

    def can_undo(self) -> bool:
        return bool(self.undo_manager.canUndo())

    def detach(self) -> None:
        center = NSNotificationCenter.defaultCenter()
        center.removeObserver_(self.undo_observer)
        center.removeObserver_(self.view_observer)
        center.removeObserver_(self.text_observer)
        self.undo_observer.callback = None
        self.view_observer.callback = None
        self.text_observer.callback = None
        self.emitted.clear()
        self.ruler.bands = None
        self.scroll.setRulersVisible_(False)
        self.scroll.setHasVerticalRuler_(False)
        self.scroll.setVerticalRulerView_(None)
        if self.text_view.nextResponder() is self.responder:
            self.text_view.setNextResponder_(self.responder.nextResponder())
        self.undo_manager.removeAllActions()
        self.responder.manager = None


# -- the comparison surface ------------------------------------------------


class CompareSurface:
    """Native state shared by both editors and the gutter of one window."""

    def __init__(
        self,
        *,
        on_select: Callable[[tuple[int, Hunk]], None],
        on_undo_available: Callable[[tuple[Side, int, bool]], None],
    ) -> None:
        self._on_select = on_select
        self._on_undo_available = on_undo_available
        self.panes: dict[Side, _Pane] = {}
        self._text_listeners: dict[Side, Callable[[], None]] = {}
        self.hunks: tuple[Hunk, ...] = ()
        self.active: int | None = None
        self.gutter = None
        self._gutter_observer: _Observer | None = None
        self._gutter_click: _Observer | None = None
        self._recognizer = None
        self._layer = None
        self._paths: list[tuple[int, Hunk, AppKit.NSBezierPath]] = []

    # editors

    def attach_pane(self, side: Side, generation: int, scroll) -> None:
        previous = self.panes.pop(side, None)
        if previous is not None:
            previous.detach()
        self.panes[side] = _Pane(self, side, generation, scroll)
        self.publish_undo(self.panes[side])
        self.redraw_gutter()

    def detach_pane(self, side: Side, scroll) -> None:
        pane = self.panes.get(side)
        if pane is not None and pane.scroll is scroll:
            del self.panes[side]
            pane.detach()
            self.redraw_gutter()

    def editor_value(self, side: Side, generation: int, model_text: str, _typed: int = 0) -> str:
        """The ``value`` to render for an editor whose model document holds ``model_text``.

        The comparison a render reads can lag the native editor: edits reach
        the model one run-loop turn after the keystroke, and the comparison
        reaches the view after that. The catalog writes ``value`` back
        whenever it differs from the native text, so a lagging render would
        rewrite the editor between keystrokes and drop or repeat characters.

        So the native text wins while the model text is unchanged since the
        last render, or is a text the editor itself held (a lagging echo of
        typing or undo). Any other model text came from outside the editor,
        such as Copy or a reload, and replaces the native text.

        ``_typed`` is unused here: the view passes its typing count so that
        Pyrolyze evaluates this call again after each keystroke.
        """
        pane = self.panes.get(side)
        if pane is None or pane.generation != generation:
            return model_text
        native = str(pane.text_view.string())
        if model_text == pane.confirmed:
            if native == model_text:
                pane.emitted.clear()
            value = native
        elif model_text in pane.emitted:
            del pane.emitted[: pane.emitted.index(model_text) + 1]
            pane.confirmed = model_text
            value = native
        else:
            pane.emitted.clear()
            pane.confirmed = model_text
            value = model_text
        pane.rendered = value
        return value

    def set_text_listener(self, side: Side, listener: Callable[[], None] | None) -> None:
        """Call ``listener`` whenever the user changes the text of ``side``.

        The engine writes an editor's last rendered ``value`` back whenever an
        update reaches it, even one that did not render the editor again
        (a toolbar's dirty flag, say). The view uses this to render the
        editor again at once, so its rendered value keeps up with typing.
        """
        if listener is None:
            self._text_listeners.pop(side, None)
        else:
            self._text_listeners[side] = listener

    def text_changed(self, side: Side) -> None:
        listener = self._text_listeners.get(side)
        if listener is not None:
            listener()

    def publish_undo(self, pane: _Pane) -> None:
        if self.panes.get(pane.side) is pane:
            self._on_undo_available((pane.side, pane.generation, pane.can_undo()))

    def undo(self, side: Side) -> None:
        pane = self.panes.get(side)
        if pane is None or not pane.can_undo():
            return
        window = pane.text_view.window()
        if window is not None:
            window.makeFirstResponder_(pane.text_view)
        pane.undo_manager.undo()

    def can_undo(self, side: Side) -> bool:
        pane = self.panes.get(side)
        return pane is not None and pane.can_undo()

    def bands(self, side: Side) -> tuple[tuple[int, int, str], ...]:
        return highlight_bands(self.hunks, side, self.active)

    def set_comparison(self, hunks: tuple[Hunk, ...], active: int | None) -> None:
        self.hunks, self.active = hunks, active
        for pane in self.panes.values():
            pane.ruler.setNeedsDisplay_(True)
        self.redraw_gutter()

    # gutter

    def attach_gutter(self, view) -> None:
        self.detach_gutter(self.gutter)
        self.gutter = view
        view.setWantsLayer_(True)
        view.setPostsFrameChangedNotifications_(True)
        owner = weakref.ref(self)

        def redraw() -> None:
            current = owner()
            if current is not None:
                current.redraw_gutter()

        def clicked(recognizer) -> None:
            current = owner()
            if current is not None:
                point = recognizer.locationInView_(recognizer.view())
                current.click_gutter((point.x, point.y))

        self._gutter_observer = _observer(redraw)
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self._gutter_observer, "changed:", AppKit.NSViewFrameDidChangeNotification, view)
        self._gutter_click = _Observer.alloc().init()
        self._gutter_click.click = clicked
        self._recognizer = AppKit.NSClickGestureRecognizer.alloc().initWithTarget_action_(
            self._gutter_click, "clicked:")
        view.addGestureRecognizer_(self._recognizer)
        # The engine replaces a plain view's subviews on every update, so the
        # connectors live in a sublayer of the gutter's backing layer instead.
        self._layer = AppKit.CALayer.layer()
        view.layer().addSublayer_(self._layer)
        self.redraw_gutter()

    def detach_gutter(self, view) -> None:
        if view is None or view is not self.gutter:
            return
        self._clear_layers()
        NSNotificationCenter.defaultCenter().removeObserver_(self._gutter_observer)
        self._gutter_observer.callback = None
        self._gutter_click.click = None
        view.removeGestureRecognizer_(self._recognizer)
        self.gutter = None
        self._gutter_observer = self._gutter_click = self._recognizer = None

    def _clear_layers(self) -> None:
        if self._layer is not None:
            self._layer.removeFromSuperlayer()
            self._layer = None
        self._paths = []

    def _edge(self, pane: _Pane, line: int, starts: list[int]) -> float:
        """The top of ``line`` in the gutter's unflipped coordinates, clamped near the gutter."""
        gutter = self.gutter
        point = gutter.convertPoint_fromView_((0, line_top(pane.text_view, line, starts)), pane.text_view)
        height = gutter.bounds().size.height
        return min(max(point.y, -height), 2 * height)

    def connector_paths(self) -> list[tuple[int, Hunk, AppKit.NSBezierPath]]:
        """One closed path per change, from its left lines to its right lines."""
        left, right = self.panes.get("left"), self.panes.get("right")
        if self.gutter is None or left is None or right is None or not self.hunks:
            return []
        width = self.gutter.bounds().size.width
        height = self.gutter.bounds().size.height
        starts = {"left": line_starts(left.text_view), "right": line_starts(right.text_view)}
        paths = []
        for index, hunk in enumerate(self.hunks):
            edges = {}
            for side, pane in (("left", left), ("right", right)):
                start, end = line_range(hunk, side)
                top = self._edge(pane, start, starts[side])
                bottom = top - 2 if start == end else self._edge(pane, end, starts[side])
                if start == end:
                    top += 1
                    bottom += 1
                edges[side] = (top, bottom)
            (lt, lb), (rt, rb) = edges["left"], edges["right"]
            if max(lt, rt) < 0 or min(lb, rb) > height:
                continue
            path = AppKit.NSBezierPath.bezierPath()
            path.moveToPoint_((0, lt))
            path.curveToPoint_controlPoint1_controlPoint2_((width, rt), (width / 2, lt), (width / 2, rt))
            path.lineToPoint_((width, rb))
            path.curveToPoint_controlPoint1_controlPoint2_((0, lb), (width / 2, rb), (width / 2, lb))
            path.closePath()
            paths.append((index, hunk, path))
        return paths

    def redraw_gutter(self) -> None:
        gutter = self.gutter
        if gutter is None or self._layer is None:
            return
        bounds = gutter.bounds()
        paths = self.connector_paths()
        self._paths = paths
        fills = [(path, _ns_color(change_color(hunk.kind, index == self.active))) for index, hunk, path in paths]

        def draw(_rect) -> bool:
            base = AppKit.NSColor.textBackgroundColor()
            for path, color in fills:
                base.setFill()
                path.fill()
                color.setFill()
                path.fill()
            return True

        image = AppKit.NSImage.imageWithSize_flipped_drawingHandler_(bounds.size, False, draw)
        AppKit.CATransaction.begin()
        AppKit.CATransaction.setDisableActions_(True)
        try:
            self._layer.setFrame_(bounds)
            window = gutter.window()
            if window is not None:
                self._layer.setContentsScale_(window.backingScaleFactor())
            self._layer.setContents_(image)
        finally:
            AppKit.CATransaction.commit()

    def click_gutter(self, point: tuple[float, float]) -> bool:
        """Select the change whose connector contains ``point``; report whether one did."""
        for index, hunk, path in reversed(self._paths):
            if path.containsPoint_(point):
                self._on_select((index, hunk))
                return True
        return False

    def close(self) -> None:
        self._text_listeners.clear()
        self.detach_gutter(self.gutter)
        for side in tuple(self.panes):
            self.panes.pop(side).detach()


def highlight_bands(hunks: tuple[Hunk, ...], side: Side, active: int | None) -> tuple[tuple[int, int, str], ...]:
    """The ``code_view`` highlights of one side: a band per change, a marker where it is empty."""
    return tuple(
        (*line_range(hunk, side), change_color(hunk.kind, index == active))
        for index, hunk in enumerate(hunks)
    )


# -- dialogs ---------------------------------------------------------------


def choose_open_path(title: str, directory: Path | None) -> Path | None:
    panel = AppKit.NSOpenPanel.openPanel()
    panel.setTitle_(title)
    panel.setCanChooseFiles_(True)
    panel.setCanChooseDirectories_(False)
    panel.setAllowsMultipleSelection_(False)
    if directory is not None:
        panel.setDirectoryURL_(AppKit.NSURL.fileURLWithPath_(str(directory)))
    if panel.runModal() != AppKit.NSModalResponseOK:
        return None
    return Path(panel.URL().path())


def choose_save_path(title: str, initial: Path | None, name: str) -> Path | None:
    panel = AppKit.NSSavePanel.savePanel()
    panel.setTitle_(title)
    if initial is not None:
        panel.setDirectoryURL_(AppKit.NSURL.fileURLWithPath_(str(initial.parent)))
        name = initial.name
    panel.setNameFieldStringValue_(name)
    if panel.runModal() != AppKit.NSModalResponseOK:
        return None
    return Path(panel.URL().path())


def ask_discard(message: str) -> bool:
    alert = AppKit.NSAlert.alloc().init()
    alert.setAlertStyle_(AppKit.NSAlertStyleWarning)
    alert.setMessageText_("Unsaved changes")
    alert.setInformativeText_(message)
    alert.addButtonWithTitle_("Cancel")
    alert.addButtonWithTitle_("Discard")
    return alert.runModal() == AppKit.NSAlertSecondButtonReturn


def show_warning(title: str, message: str) -> None:
    alert = AppKit.NSAlert.alloc().init()
    alert.setAlertStyle_(AppKit.NSAlertStyleWarning)
    alert.setMessageText_(title)
    alert.setInformativeText_(message)
    alert.runModal()


# The dialogs go through this table so a test can answer them.
DIALOGS: dict[str, Callable[..., object]] = {
    "open": choose_open_path,
    "save": choose_save_path,
    "discard": ask_discard,
    "warning": show_warning,
}


def confirm_discard(runtime: FileCompareRuntime, sides: tuple[Side, ...]) -> bool:
    dirty = []
    for side in sides:
        document = runtime.document(side)
        if document.dirty:
            dirty.append(document.path.name if document.path else f"{side} buffer")
    if not dirty:
        return True
    return bool(DIALOGS["discard"](f"Discard unsaved changes in {', '.join(dirty)}?"))


def open_document(runtime: FileCompareRuntime, side: Side) -> None:
    document = runtime.document(side)
    path = DIALOGS["open"](f"Open {side} file", document.path.parent if document.path else None)
    if path is None or not confirm_discard(runtime, (side,)):
        return
    try:
        runtime.load(side, path)
    except (OSError, ValueError) as error:
        DIALOGS["warning"](f"Could not open {side} file", str(error))


def save_document(runtime: FileCompareRuntime, side: Side, *, choose_path: bool = False) -> None:
    document = runtime.document(side)
    path = document.path
    save_as = choose_path or path is None
    if save_as:
        path = DIALOGS["save"](f"Save {side} file", path, f"{side}.txt")
        if path is None:
            return
    try:
        runtime.save(side, path, overwrite=save_as)
    except (OSError, ValueError) as error:
        DIALOGS["warning"](f"Could not save {side} file", str(error))


__all__ = [
    "CHANGE_COLORS", "DIALOGS", "GUTTER_WIDTH", "CompareSurface", "change_color", "confirm_discard",
    "highlight_bands", "line_range", "open_document", "save_document",
]
