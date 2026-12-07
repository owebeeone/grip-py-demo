"""The GRIP graph and edit commands for a two-way file comparison."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from itertools import count
from pathlib import Path
from typing import Literal

from grip_core import (
    AsyncTapParams,
    AtomValueTap,
    FunctionTapComputeArgs,
    Grip,
    GripContext,
    GripRegistry,
    Grok,
    create_async_tap,
    create_atom_value_tap,
    create_function_tap,
)

from .documents import Document, load_document, save_document

type Side = Literal["left", "right"]


@dataclass(frozen=True)
class Hunk:
    kind: str
    left_start: int
    left_end: int
    right_start: int
    right_end: int


@dataclass(frozen=True)
class Comparison:
    left: Document
    right: Document
    hunks: tuple[Hunk, ...] = ()
    active: int | None = None
    pending: bool = True
    navigation: int = 0
    error: str | None = None


@dataclass(frozen=True)
class UndoAvailability:
    """The document generation that can be undone in each editor, if any."""

    left: int | None = None
    right: int | None = None


@dataclass(frozen=True)
class PaneControls:
    side: Side
    path: Path | None
    dirty: bool
    can_save: bool
    can_undo: bool


@dataclass(frozen=True)
class PaneActions:
    open_file: Callable[[], None]
    save: Callable[[], None]
    save_as: Callable[[], None]
    undo: Callable[[], None]


@dataclass(frozen=True)
class _DiffRequest:
    revision: int
    left: str
    right: str


@dataclass(frozen=True)
class _DiffResult:
    revision: int
    hunks: tuple[Hunk, ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class _State:
    left: Document
    right: Document
    request: _DiffRequest
    active: int = 0
    navigation: int = 0

    def with_document(self, side: Side, document: Document) -> _State:
        previous = getattr(self, side)
        if document is previous:
            return self
        updated = replace(self, **{side: document})
        if previous.generation != document.generation or previous.text != document.text:
            request = _DiffRequest(self.request.revision + 1, updated.left.text, updated.right.text)
            updated = replace(updated, request=request)
        if previous.generation != document.generation:
            return replace(updated, active=0)
        return updated


_LEFT_SAMPLE = """Field station briefing

Start time: 08:30
Meet at the north gate.

Bring a notebook and water.
Return before sunset.

Send the log to the duty officer.
"""
_RIGHT_SAMPLE = """Field station briefing

Start time: 09:00
Meet at the north gate.

Bring a notebook and water.
Pack a spare radio battery.
Return before sunset.

Share the log with the research team.
"""


def _initial_state(samples: tuple[str, str]) -> _State:
    left, right = samples
    return _State(Document.sample(left, 1), Document.sample(right, 2), _DiffRequest(0, left, right))


_INITIAL_STATE = _initial_state((_LEFT_SAMPLE, _RIGHT_SAMPLE))

_REGISTRY = GripRegistry()
_STATE = _REGISTRY.add("FileCompare.State", _INITIAL_STATE)
_DIFF_REQUEST = _REGISTRY.add("FileCompare.DiffRequest", _INITIAL_STATE.request)
_DIFF_RESULT = _REGISTRY.add("FileCompare.DiffResult", value_type=_DiffResult)
COMPARISON = _REGISTRY.add("FileCompare.Comparison", Comparison(_INITIAL_STATE.left, _INITIAL_STATE.right))
UNDO_AVAILABLE = _REGISTRY.add("FileCompare.UndoAvailable", UndoAvailability())
_PANE_SIDE = _REGISTRY.add("FileCompare.PaneSide", value_type=str)
PANE_CONTROLS = _REGISTRY.add("FileCompare.PaneControls", value_type=PaneControls)
PANE_ACTIONS = _REGISTRY.add("FileCompare.PaneActions", value_type=PaneActions)
PANE_DOCUMENT = _REGISTRY.add("FileCompare.PaneDocument", value_type=Document)


def _lines(text: str) -> list[str]:
    lines = text.split("\n")
    complete = [line + "\n" for line in lines[:-1]]
    if lines[-1]:
        complete.append(lines[-1])
    return complete


def _diff(request: _DiffRequest) -> _DiffResult:
    if request.left == request.right:
        return _DiffResult(request.revision)
    left, right = _lines(request.left), _lines(request.right)
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    hunks = tuple(Hunk(*opcode) for opcode in matcher.get_opcodes() if opcode[0] != "equal")
    return _DiffResult(request.revision, hunks)


def _active_hunk(state: _State, result: _DiffResult | None) -> int | None:
    if result is None or result.revision != state.request.revision or not result.hunks:
        return None
    return min(state.active, len(result.hunks) - 1)


def _comparison(params: FunctionTapComputeArgs) -> dict[Grip, Comparison]:
    state = params.get_home_param(_STATE)
    result = params.get_home_param(_DIFF_RESULT)
    if result is not None and result.revision != state.request.revision:
        result = None
    return {COMPARISON: Comparison(
        left=state.left,
        right=state.right,
        hunks=() if result is None else result.hunks,
        active=_active_hunk(state, result),
        pending=result is None,
        navigation=state.navigation,
        error=None if result is None else result.error,
    )}


def _pane_values(params: FunctionTapComputeArgs) -> dict[Grip, PaneControls | Document | None]:
    side = params.get_destination_param(_PANE_SIDE)
    if side not in ("left", "right"):
        return {PANE_CONTROLS: None, PANE_DOCUMENT: None}

    document = getattr(params.get_home_param(_STATE), side)
    undo_generation = getattr(params.get_home_param(UNDO_AVAILABLE), side)
    controls = PaneControls(
        side=side,
        path=document.path,
        dirty=document.dirty,
        can_save=document.dirty or document.path is None,
        can_undo=undo_generation == document.generation,
    )
    return {PANE_CONTROLS: controls, PANE_DOCUMENT: document}


class FileCompareRuntime:
    """Own the editable documents and the asynchronous comparison graph."""

    def __init__(self, *, samples: tuple[str, str] | None = None) -> None:
        self.grok = Grok(_REGISTRY)
        self.context = self.grok.main_presentation_context
        self._generation = count(3)
        self._state = create_atom_value_tap(
            _STATE, initial=_INITIAL_STATE if samples is None else _initial_state(samples),
        )
        self._undo_available = create_atom_value_tap(UNDO_AVAILABLE)
        self._workers = ThreadPoolExecutor(max_workers=1)
        # The named-child cache is weak, so retain the panes for the runtime's lifetime.
        self._pane_contexts: dict[Side, GripContext] = {}
        self._pane_actions: dict[Side, AtomValueTap] = {}
        for side in ("left", "right"):
            context = self.context.get_or_create_child_context(side)
            actions = create_atom_value_tap(PANE_ACTIONS)
            context.register_tap(create_atom_value_tap(_PANE_SIDE, initial=side))
            context.register_tap(actions)
            self._pane_contexts[side] = context
            self._pane_actions[side] = actions

        home = self.grok.main_home_context
        home.register_tap(self._state)
        home.register_tap(self._undo_available)
        home.register_tap(create_function_tap(
            provides=(PANE_CONTROLS, PANE_DOCUMENT),
            home_param_grips=(_STATE, UNDO_AVAILABLE),
            destination_param_grips=(_PANE_SIDE,),
            compute=_pane_values,
        ))
        home.register_tap(create_function_tap(
            provides=(_DIFF_REQUEST,),
            home_param_grips=(_STATE,),
            compute=lambda params: {_DIFF_REQUEST: params.get_home_param(_STATE).request},
        ))
        home.register_tap(create_async_tap(
            provides=(_DIFF_RESULT,),
            home_param_grips=(_DIFF_REQUEST,),
            request_key_of=lambda params: str(params.home_params[_DIFF_REQUEST].revision),
            cleanup_delay_ms=0,
            fetcher=self._fetch_diff,
        ))
        home.register_tap(create_function_tap(
            provides=(COMPARISON,),
            home_param_grips=(_STATE, _DIFF_RESULT),
            compute=_comparison,
        ))
        self._result = self.grok.query(_DIFF_RESULT, home)

    def set_pane_actions(self, side: Side, actions: PaneActions) -> None:
        self._pane_actions[side].set(actions)

    async def _fetch_diff(self, params: AsyncTapParams) -> dict[Grip, _DiffResult]:
        request = params.home_params[_DIFF_REQUEST]
        await asyncio.sleep(0.06)
        try:
            result = await asyncio.get_running_loop().run_in_executor(self._workers, _diff, request)
        except Exception as error:
            result = _DiffResult(request.revision, error=f"Could not compare documents: {error}")
        return {_DIFF_RESULT: result}

    def document(self, side: Side) -> Document:
        return getattr(self._state.get(), side)

    def load(self, side: Side, path: Path) -> None:
        document = load_document(path, next(self._generation))
        self._state.update(lambda state: state.with_document(side, document))

    def save(self, side: Side, path: Path | None = None, *, overwrite: bool = False) -> None:
        other_side = "right" if side == "left" else "left"

        def save_current(state: _State) -> _State:
            saved = save_document(
                getattr(state, side), getattr(state, other_side), path, overwrite=overwrite,
            )
            return state.with_document(side, saved)

        self._state.update(save_current)

    def edit(self, side: Side, generation: int, text: str) -> None:
        def edit_current(state: _State) -> _State:
            document = getattr(state, side)
            if document.generation != generation:
                return state
            return state.with_document(side, document.with_text(text))

        self._state.update(edit_current)

    def set_undo_available(self, event: tuple[Side, int, bool]) -> None:
        side, generation, available = event
        if self.document(side).generation == generation:
            self._undo_available.update(lambda current: replace(
                current, **{side: generation if available else None},
            ))

    def previous_change(self) -> None:
        self._navigate(-1)

    def next_change(self) -> None:
        self._navigate(1)

    def select_change(self, selection: tuple[int, Hunk]) -> None:
        index, hunk = selection

        def select_current(state: _State) -> _State:
            result = self._result.get()
            if result is None or result.revision != state.request.revision:
                return state
            if not 0 <= index < len(result.hunks) or result.hunks[index] != hunk:
                return state
            return state if state.active == index else replace(state, active=index)

        self._state.update(select_current)

    def _navigate(self, direction: int) -> None:
        def navigate_current(state: _State) -> _State:
            result = self._result.get()
            index = _active_hunk(state, result)
            if result is None or index is None:
                return state
            index = (index + direction) % len(result.hunks)
            return replace(state, active=index, navigation=state.navigation + 1)

        self._state.update(navigate_current)

    def copy_change(self, source_side: Side) -> bool:
        copied = False

        def copy_current(state: _State) -> _State:
            nonlocal copied
            result = self._result.get()
            index = _active_hunk(state, result)
            if result is None or index is None:
                return state
            hunk = result.hunks[index]
            source = getattr(state, source_side)
            target_side = "right" if source_side == "left" else "left"
            target = getattr(state, target_side)
            ranges = {
                "left": slice(hunk.left_start, hunk.left_end),
                "right": slice(hunk.right_start, hunk.right_end),
            }
            lines = _lines(target.text)
            lines[ranges[target_side]] = _lines(source.text)[ranges[source_side]]
            updated = target.with_text("".join(lines))
            copied = updated is not target
            return state.with_document(target_side, updated)

        self._state.update(copy_current)
        return copied

    def close(self) -> None:
        try:
            self.grok.close()
        finally:
            self._workers.shutdown(wait=False, cancel_futures=True)
