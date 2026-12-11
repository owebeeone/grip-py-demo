#@pyrolyze
# Inspired by the two-way file view in Meld Qt.
# https://github.com/Alexander-r/meld-qt
"""The file comparison, authored with the generated AppKit library.

The layout follows the layout-mounts Author View: two editors share the
width equally around a fixed-width connector gutter. The toolbars above the
editors use the same weights, so each one stays over its own pane.
"""

from bisect import bisect_right
from dataclasses import dataclass
from functools import partial

import AppKit

from grip_pyrolyze import use_grip

from pyrolyze.api import keyed, mount, pyrolyze, use_effect, use_state
from pyrolyze.windows import Window, WindowRoot
from pyrolyze_appkit.generated_library import AppKitUiLibrary as AK

from .app import APPLICATION_NAME, CompareApp
from grip_file_compare_demo.documents import Document
from grip_file_compare_demo.model import (
    COMPARISON, PANE_ACTIONS, UNDO_AVAILABLE, Comparison, Hunk, Side, UndoAvailability,
)
from .native import GUTTER_WIDTH, confirm_discard, highlight_bands, line_range

# Lines shown above a change that navigation scrolls to.
CONTEXT_LINES = 3


def change_status(comparison: Comparison) -> str:
    if comparison.error:
        return comparison.error
    if comparison.pending:
        return "Comparing…"
    if not comparison.hunks:
        return "Files match"
    if comparison.active is None:
        return f"{len(comparison.hunks)} changes"
    return f"Change {comparison.active + 1} of {len(comparison.hunks)}"


def pane_title(side: Side, path, dirty: bool) -> str:
    title = f"{side.capitalize()} · {path.name if path else 'Untitled'}"
    return title + " *" if dirty else title


def other_side(side: Side) -> Side:
    return "right" if side == "left" else "left"


def linked_line(hunks: tuple[Hunk, ...], side: Side, line: int) -> int:
    """The line of the other pane that corresponds to ``line`` of ``side``.

    Inside a change the position is scaled across the two ranges; between
    changes the panes keep the offset of the last change above.
    """
    other = other_side(side)
    ends = [line_range(hunk, side)[1] for hunk in hunks]
    index = bisect_right(ends, line)
    if index < len(hunks):
        start, end = line_range(hunks[index], side)
        other_start, other_end = line_range(hunks[index], other)
        if start <= line:
            return other_start + (line - start) * (other_end - other_start) // (end - start)
        return other_start + line - start
    if hunks:
        _, end = line_range(hunks[-1], side)
        _, other_end = line_range(hunks[-1], other)
        return max(0, line + other_end - end)
    return line


def change_at_line(hunks: tuple[Hunk, ...], side: Side, line: int) -> int | None:
    """The change whose lines, or whose empty-side marker, contain ``line``."""
    for index, hunk in enumerate(hunks):
        start, end = line_range(hunk, side)
        if start <= line < end or start == end == line:
            return index
    return None


@dataclass(frozen=True)
class ScrollLink:
    """The top line each pane is asked to show.

    ``navigation`` records the comparison's navigation count when the user
    last scrolled; a newer count means a change was just selected with
    Previous or Next, so both panes scroll to it. A pane the user scrolled
    itself is left alone (``None``) while the other pane follows it.
    """

    navigation: int = 0
    left: int | None = None
    right: int | None = None


def top_lines(comparison: Comparison, link: ScrollLink) -> tuple[int | None, int | None]:
    active = comparison.active
    if comparison.navigation != link.navigation and active is not None and active < len(comparison.hunks):
        hunk = comparison.hunks[active]
        return (max(0, hunk.left_start - CONTEXT_LINES), max(0, hunk.right_start - CONTEXT_LINES))
    return link.left, link.right


def _leading(view) -> None:
    view.setAlignment_(AppKit.NSLayoutAttributeLeading)
    view.setEdgeInsets_((12, 12, 12, 12))


@pyrolyze
def file_controls(app: CompareApp, side: Side, document: Document, can_undo: bool) -> None:
    context = app.pane_context(side)
    actions = use_grip(PANE_ACTIONS, context)
    if actions is None:
        return

    with AK.row(spacing=6):
        with mount(AK.mounts.views(stretch=1, hugging=200.0, compression=250.0)):
            AK.paragraph(value=pane_title(side, document.path, document.dirty), style="headline")
        AK.button(title="Open…", on_click=actions.open_file)
        AK.button(title="Save", enabled=document.dirty or document.path is None, on_click=actions.save)
        AK.button(title="Save As…", on_click=actions.save_as)
        AK.button(title="Undo", enabled=can_undo, on_click=actions.undo)


@pyrolyze
def file_toolbar(app: CompareApp, comparison: Comparison, undo: UndoAvailability) -> None:
    with AK.row(spacing=0):
        with mount(AK.mounts.views(stretch=1)):
            file_controls(app, "left", comparison.left, undo.left == comparison.left.generation)
        AK.view(min_width=GUTTER_WIDTH, max_width=GUTTER_WIDTH, max_height=1.0)
        with mount(AK.mounts.views(stretch=1)):
            file_controls(app, "right", comparison.right, undo.right == comparison.right.generation)


@pyrolyze
def comparison_controls(app: CompareApp, comparison: Comparison) -> None:
    runtime = app.runtime
    can_navigate = bool(comparison.hunks) and not comparison.pending
    can_copy = can_navigate and comparison.active is not None

    with AK.row(spacing=8):
        AK.button(title="Previous change", enabled=can_navigate, on_click=runtime.previous_change)
        AK.button(title="Next change", enabled=can_navigate, on_click=runtime.next_change)
        with mount(AK.mounts.views(stretch=1, hugging=200.0)):
            AK.paragraph(value=change_status(comparison), alignment="center")
        AK.button(title="Copy ←", enabled=can_copy, on_click=partial(runtime.copy_change, "right"))
        AK.button(title="Copy →", enabled=can_copy, on_click=partial(runtime.copy_change, "left"))


@pyrolyze
def editor(app: CompareApp, comparison: Comparison, side: Side, top_line, on_scroll) -> None:
    runtime = app.runtime
    surface = app.surface
    document = comparison.left if side == "left" else comparison.right

    def select_line(line: int) -> None:
        index = change_at_line(comparison.hunks, side, line)
        if index is not None and not comparison.pending and index != comparison.active:
            runtime.select_change((index, comparison.hunks[index]))

    # A newly opened file gets a new native editor, so its undo history starts empty.
    for current in keyed((document,), key=lambda item: item.generation):
        AK.code_view(
            value=surface.editor_value(side, current.generation, current.text),
            highlights=highlight_bands(comparison.hunks, side, comparison.active),
            top_line=top_line,
            min_width=160.0,
            min_height=160.0,
            on_edit=partial(runtime.edit, side, current.generation),
            on_scroll=on_scroll,
            on_select_line=select_line,
            on_mount=partial(surface.attach_pane, side, current.generation),
            on_unmount=partial(surface.detach_pane, side),
        )


@pyrolyze
def compare_editors(app: CompareApp, comparison: Comparison) -> None:
    link, set_link = use_state(ScrollLink())
    left_top, right_top = top_lines(comparison, link)
    surface = app.surface

    def follow(side: Side, line: int) -> None:
        mapped = linked_line(comparison.hunks, side, line)
        if side == "left":
            set_link(ScrollLink(comparison.navigation, None, mapped))
        else:
            set_link(ScrollLink(comparison.navigation, mapped, None))

    use_effect(lambda: surface.set_comparison(comparison.hunks, comparison.active),
               deps=(comparison.hunks, comparison.active))

    with AK.row(spacing=0):
        with mount(AK.mounts.views(stretch=1)):
            editor(app, comparison, "left", left_top, partial(follow, "left"))
        AK.view(
            min_width=GUTTER_WIDTH, max_width=GUTTER_WIDTH,
            on_mount=surface.attach_gutter, on_unmount=surface.detach_gutter,
        )
        with mount(AK.mounts.views(stretch=1)):
            editor(app, comparison, "right", right_top, partial(follow, "right"))


@pyrolyze
def comparison_content(app: CompareApp) -> None:
    comparison = use_grip(COMPARISON, app.runtime.context)
    undo = use_grip(UNDO_AVAILABLE, app.runtime.context)
    with AK.column(spacing=8, on_mount=_leading):
        file_toolbar(app, comparison, undo)
        comparison_controls(app, comparison)
        with mount(AK.mounts.views(stretch=1)):
            compare_editors(app, comparison)


@pyrolyze
def file_compare(app: CompareApp) -> None:
    window_open, set_window_open = use_state(True)
    close_requested, set_close_requested = use_state(False)

    def confirm_close() -> None:
        if close_requested:
            if confirm_discard(app.runtime, ("left", "right")):
                set_window_open(False)
            set_close_requested(False)

    use_effect(confirm_close, deps=(close_requested,))

    with WindowRoot():
        if window_open:
            with Window(
                APPLICATION_NAME, width=1100, height=680, min_width=920, min_height=500, center=True,
                on_close_requested=lambda: set_close_requested(True),
                on_unmount=app.window_unmounted,
            ):
                comparison_content(app)
