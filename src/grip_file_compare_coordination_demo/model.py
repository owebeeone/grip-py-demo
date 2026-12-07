"""A stock-widget comparison driven by GRIP pane observations and commands."""

from dataclasses import dataclass, replace
from importlib.resources import files
from itertools import count
from pathlib import Path

from grip_core import GripRegistry, create_atom_value_tap
from grip_file_compare_demo.model import (
    COMPARISON as FILE_COMPARISON,
    PANE_DOCUMENT as PANE_DOCUMENT,
    Comparison as FileComparison,
    FileCompareRuntime,
    Hunk,
    Side,
)


SIDES: tuple[Side, Side] = ("left", "right")


@dataclass(frozen=True)
class Viewport:
    first: int
    edges: tuple[float, ...]
    height: int
    scroll_value: int
    scroll_limit: int
    line_height: float

    def y(self, line: int) -> float:
        index = line - self.first
        last = len(self.edges) - 1
        if 0 <= index <= last:
            return self.edges[index]
        if index < 0:
            return self.edges[0] - min(self.height, -index * (self.edges[1] - self.edges[0]))
        return self.edges[last] + min(self.height, (index - last) * (self.edges[last] - self.edges[last - 1]))

    def can_scroll(self, delta: float) -> bool:
        if delta > 0:
            return self.scroll_value < self.scroll_limit
        return delta < 0 and self.scroll_value > 0


@dataclass(frozen=True)
class PaneState:
    side: Side
    viewport: Viewport | None = None
    scroll_revision: int = 0


@dataclass(frozen=True)
class EditObservation:
    generation: int
    text: str


@dataclass(frozen=True)
class UndoObservation:
    generation: int
    available: bool


@dataclass(frozen=True)
class PaneCommand:
    revision: int
    line: int | None = None  # None requests native Undo.
    generation: int | None = None


@dataclass(frozen=True)
class Selection:
    revision: int
    index: int
    hunk: Hunk


@dataclass(frozen=True)
class Comparison:
    hunks: tuple[Hunk, ...]
    active: int | None
    left: Viewport | None
    right: Viewport | None
    pending: bool = False
    error: str | None = None
    navigation: int = 0


_REGISTRY = GripRegistry()
PANE_STATE = _REGISTRY.add("Coordination.PaneState", value_type=PaneState)
PANE_EDIT = _REGISTRY.add("Coordination.PaneEdit", value_type=EditObservation)
PANE_UNDO = _REGISTRY.add("Coordination.PaneUndo", value_type=UndoObservation)
PANE_COMMAND = _REGISTRY.add("Coordination.PaneCommand", value_type=PaneCommand)
PANE_SCROLL_TARGET = _REGISTRY.add("Coordination.PaneScrollTarget", 0.0)
PANE_SELECTION = _REGISTRY.add("Coordination.PaneSelection", value_type=Selection)
PANE_PORT = _REGISTRY.add("Coordination.PanePort", value_type=object)
GUTTER_PORT = _REGISTRY.add("Coordination.GutterPort", value_type=object)
GUTTER_SELECTION = _REGISTRY.add("Coordination.GutterSelection", value_type=Selection)
COMPARISON = _REGISTRY.add("Coordination.Comparison", value_type=Comparison)


def _sample_texts() -> tuple[str, str]:
    samples = files(__package__).joinpath("samples")
    return (
        samples.joinpath("left.txt").read_text(encoding="utf-8"),
        samples.joinpath("right.txt").read_text(encoding="utf-8"),
    )


def line_range(hunk: Hunk, side: Side) -> tuple[int, int]:
    return (hunk.left_start, hunk.left_end) if side == "left" else (hunk.right_start, hunk.right_end)


def corresponding_line(hunks: tuple[Hunk, ...], side: Side, line: int) -> int:
    other = "right" if side == "left" else "left"
    offset = 0
    for hunk in hunks:
        start, end = line_range(hunk, side)
        target, target_end = line_range(hunk, other)
        if line < start:
            break
        if line < end:
            return target + (line - start) * (target_end - target) // (end - start)
        offset = target_end - end
    return line + offset


class CoordinationRuntime:
    """Listen to each pane's GRIPs and publish shared comparison and scroll results."""

    def __init__(self, paths: tuple[Path, Path] | None = None) -> None:
        self.files = FileCompareRuntime(samples=_sample_texts() if paths is None else None)
        if paths is not None:
            try:
                for side, path in zip(SIDES, paths, strict=True):
                    self.files.load(side, path)
            except (OSError, ValueError):
                self.files.close()
                raise
        self.grok = self.files.grok
        self.context = self.files.context
        self.panes = {side: self.context.get_or_create_child_context(side) for side in SIDES}
        self._latest = {side: PaneState(side) for side in SIDES}
        self._serial = count(1)
        self._states = {side: create_atom_value_tap(PANE_STATE, initial=self._latest[side]) for side in SIDES}
        self._edits = {side: create_atom_value_tap(PANE_EDIT) for side in SIDES}
        self._undo = {side: create_atom_value_tap(PANE_UNDO) for side in SIDES}
        self._commands = {side: create_atom_value_tap(PANE_COMMAND) for side in SIDES}
        self._scroll_targets = {side: create_atom_value_tap(PANE_SCROLL_TARGET) for side in SIDES}
        self._selections = {side: create_atom_value_tap(PANE_SELECTION) for side in SIDES}
        self._gutter_selection = create_atom_value_tap(GUTTER_SELECTION)
        file_comparison = self.grok.query(FILE_COMPARISON, self.context)
        self._file_comparison = file_comparison.get()
        self._comparison = create_atom_value_tap(COMPARISON, initial=self._comparison_value())
        home = self.grok.main_home_context
        home.register_tap(self._comparison)
        home.register_tap(self._gutter_selection)
        self._unsubscribe = [
            self.grok.query(GUTTER_SELECTION, home).subscribe_priority(self._selected),
            file_comparison.subscribe(self._compared),
        ]
        for side, context in self.panes.items():
            context.register_tap(self._states[side])
            context.register_tap(self._edits[side])
            context.register_tap(self._undo[side])
            context.register_tap(self._commands[side])
            context.register_tap(self._scroll_targets[side])
            context.register_tap(self._selections[side])
            self._unsubscribe.extend((
                self.grok.query(PANE_STATE, context).subscribe(self._observed),
                self.grok.query(PANE_SELECTION, context).subscribe_priority(self._selected),
                self.grok.query(PANE_EDIT, context).subscribe_priority(
                    lambda event, side=side: self._edited(side, event),
                ),
                self.grok.query(PANE_UNDO, context).subscribe_priority(
                    lambda event, side=side: self._undo_observed(side, event),
                ),
            ))

    def _comparison_value(self) -> Comparison:
        files = self._file_comparison
        return Comparison(
            files.hunks, files.active, self._latest["left"].viewport, self._latest["right"].viewport,
            pending=files.pending, error=files.error, navigation=files.navigation,
        )

    def observe_text(self, side: Side, generation: int, text: str) -> None:
        self._edits[side].set(EditObservation(generation, text))

    def observe_undo(self, side: Side, generation: int, can_undo: bool) -> None:
        self._undo[side].set(UndoObservation(generation, can_undo))

    def observe_viewport(self, side: Side, viewport: Viewport, *, user_scroll: bool) -> None:
        self._states[side].update(lambda state: replace(
            state, viewport=viewport, scroll_revision=state.scroll_revision + int(user_scroll),
        ))

    def select(self, index: int, hunk: Hunk, side: Side | None = None) -> None:
        tap = self._gutter_selection if side is None else self._selections[side]
        tap.set(Selection(next(self._serial), index, hunk))

    def undo(self, side: Side) -> None:
        generation = self.files.document(side).generation
        self._commands[side].set(PaneCommand(next(self._serial), generation=generation))

    def gutter_scroll(self, *, lines: float, pixels: int) -> None:
        direction = pixels or lines
        left, right = (self._states[side].get().viewport for side in SIDES)
        target = "left"
        viewport = left
        if right is not None and right.can_scroll(direction) and (left is None or not left.can_scroll(direction)):
            target = "right"
            viewport = right
        if viewport is None or not direction:
            return
        delta = pixels / viewport.line_height if pixels else lines
        limit = viewport.scroll_limit
        self._scroll_targets[target].update(lambda value: max(0.0, min(limit, min(value, limit) + delta)))

    def scroll_target(self, side: Side) -> float:
        return self._scroll_targets[side].get()

    def rebase_scroll(self, side: Side, position: int) -> None:
        self._scroll_targets[side].set(float(position))

    def _observed(self, value: PaneState | None) -> None:
        if value is None:
            return
        side = value.side
        previous = self._latest[side]
        self._latest[side] = value
        self._comparison.set(self._comparison_value())
        if value.viewport is not None and previous.scroll_revision != value.scroll_revision:
            other = "right" if side == "left" else "left"
            files = self._file_comparison
            line = corresponding_line(files.hunks, side, value.viewport.first)
            generation = getattr(files, other).generation
            self._commands[other].set(PaneCommand(next(self._serial), line, generation))

    def _edited(self, side: Side, value: EditObservation | None) -> None:
        if value is not None:
            self.files.edit(side, value.generation, value.text)

    def _undo_observed(self, side: Side, value: UndoObservation | None) -> None:
        if value is not None:
            self.files.set_undo_available((side, value.generation, value.available))

    def _compared(self, value: FileComparison | None) -> None:
        if value is None:
            return
        previous = self._file_comparison
        self._file_comparison = value
        self._comparison.set(self._comparison_value())
        if value.active is not None and value.navigation != previous.navigation:
            hunk = value.hunks[value.active]
            for side in SIDES:
                line, _ = line_range(hunk, side)
                generation = getattr(value, side).generation
                self._commands[side].set(PaneCommand(next(self._serial), line, generation))

    def _selected(self, value: Selection | None) -> None:
        if value is not None:
            self.files.select_change((value.index, value.hunk))

    def close(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self.files.close()
