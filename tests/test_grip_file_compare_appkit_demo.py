"""Exercise the AppKit file comparison through its retained native controls.

Each test mounts the authored view in a real window, drives the native
buttons and editors, and waits for the asynchronous comparison to reach the
window through the main run loop.
"""

from __future__ import annotations

from codecs import BOM_UTF8
from collections.abc import Callable
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="native AppKit")

if sys.platform == "darwin":
    AppKit = pytest.importorskip("AppKit")
    pytest.importorskip("pyrolyze_appkit")
    import pyrolyze  # noqa: F401  Installs the compiler hook before the authored view is imported.
    from Foundation import NSDate, NSRunLoop

    from grip_file_compare_appkit_demo import native
    from grip_file_compare_appkit_demo.app import CompareApp
    from grip_file_compare_appkit_demo.main import build_app_root, install_menus
    from grip_file_compare_appkit_demo.view import linked_line
    from grip_file_compare_demo.model import FileCompareRuntime, Hunk


def pump(seconds: float = 0.02) -> None:
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))


def fire(control) -> None:
    control.sendAction_to_(control.action(), control.target())


class Window:
    """The mounted comparison and handles on its retained native controls."""

    def __init__(self, runtime: FileCompareRuntime) -> None:
        self.runtime = runtime
        self.app = CompareApp(runtime)
        self.errors: list[BaseException] = []
        self.root = build_app_root(self.app, report_error=self.errors.append)
        self.root.show()

    @property
    def column(self):
        return self.root.view

    def _rows(self):
        toolbar, controls, editors = self.column.arrangedSubviews()
        return toolbar, controls, editors

    def pane_controls(self, side: str):
        toolbar = self._rows()[0]
        left, _spacer, right = toolbar.arrangedSubviews()
        title, open_button, save, save_as, undo = (left if side == "left" else right).arrangedSubviews()
        return {"title": title, "open": open_button, "save": save, "save_as": save_as, "undo": undo}

    def controls(self):
        previous, following, status, copy_left, copy_right = self._rows()[1].arrangedSubviews()
        return {"previous": previous, "next": following, "status": status,
                "copy_left": copy_left, "copy_right": copy_right}

    def editors(self):
        left, gutter, right = self._rows()[2].arrangedSubviews()
        return left, gutter, right

    def scroll(self, side: str):
        left, _gutter, right = self.editors()
        return left if side == "left" else right

    def text(self, side: str) -> str:
        return str(self.scroll(side).documentView().string())

    def controller(self, side: str):
        return self.root.host.engine.controllers[id(self.scroll(side))]

    def status(self) -> str:
        return str(self.controls()["status"].stringValue())

    def wait_for(self, condition: Callable[[], bool], what: str) -> None:
        deadline = monotonic() + 5
        while not condition():
            if monotonic() >= deadline:
                pytest.fail(f"{what} did not arrive (status {self.status()!r}, errors {self.errors!r})")
            pump()

    def close(self) -> None:
        window = next(iter(self.root.windows), None)
        try:
            self.root.close()
        finally:
            self.app.close()
        assert not self.root.host.engine.controllers and not self.root.host.engine.objects
        if window is not None:
            assert not window.isVisible()


@pytest.fixture
def make_window():
    windows: list[Window] = []
    runtimes: list[FileCompareRuntime] = []

    def make(*, samples: tuple[str, str] | None = None, paths: tuple[Path, Path] | None = None) -> Window:
        runtime = FileCompareRuntime(samples=samples)
        runtimes.append(runtime)
        if paths is not None:
            runtime.load("left", paths[0])
            runtime.load("right", paths[1])
        window = Window(runtime)
        windows.append(window)
        return window

    try:
        yield make
    finally:
        try:
            for window in windows:
                window.close()
        finally:
            for runtime in runtimes:
                runtime.close()


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch):
    """Answer the native dialogs from a test, recording every request."""
    answers: dict[str, object] = {}
    asked: list[tuple[str, tuple]] = []

    def respond(kind: str):
        def answer(*args):
            asked.append((kind, args))
            return answers.get(kind)
        return answer

    for kind in tuple(native.DIALOGS):
        monkeypatch.setitem(native.DIALOGS, kind, respond(kind))
    return answers, asked


def test_open_navigate_copy_undo_edit_and_save(make_window, dialogs, tmp_path: Path) -> None:
    answers, asked = dialogs
    left_path, right_path = tmp_path / "left.txt", tmp_path / "right.txt"
    left_path.write_text("Header 🚀\nleft start\nunchanged\nleft end", encoding="utf-8")
    right_path.write_bytes(BOM_UTF8 + "Header 🚀\nright start\nunchanged\nright end".replace("\n", "\r\n").encode())
    window = make_window(paths=(left_path, right_path))
    assert tuple(window.root.windows[0].contentMinSize()) == (920, 500)
    controls = window.controls()
    left, right = window.pane_controls("left"), window.pane_controls("right")

    window.wait_for(lambda: window.status() == "Change 1 of 2", "the first comparison")
    assert window.text("left").startswith("Header 🚀\nleft start")
    assert str(left["title"].stringValue()) == "Left · left.txt"
    assert str(right["title"].stringValue()) == "Right · right.txt"
    assert not left["save"].isEnabled() and not right["undo"].isEnabled()
    # Each change is a band on both editors, stronger while it is selected.
    assert window.controller("left").values["highlights"] == (
        (1, 2, native.change_color("replace", True)), (3, 4, native.change_color("replace", False)),
    )

    fire(controls["next"])
    window.wait_for(lambda: window.status() == "Change 2 of 2", "navigation")
    assert window.controller("right").values["highlights"][1][2] == native.change_color("replace", True)

    fire(controls["copy_right"])
    window.wait_for(lambda: window.text("right").endswith("unchanged\nleft end"), "the copied change")
    window.wait_for(lambda: right["undo"].isEnabled() and right["save"].isEnabled(), "the right pane's undo")
    assert str(right["title"].stringValue()) == "Right · right.txt *"
    assert not left["undo"].isEnabled()
    window.wait_for(lambda: window.status() == "Change 1 of 1", "the comparison after the copy")

    # Each editor keeps its own history: Undo reverts the copy in the right pane only.
    fire(right["undo"])
    window.wait_for(lambda: window.text("right").endswith("unchanged\nright end"), "the undo")
    window.wait_for(lambda: str(right["title"].stringValue()) == "Right · right.txt", "the clean title")
    window.wait_for(lambda: not right["undo"].isEnabled(), "the empty undo history")

    # Typing in the native editor flows through on_edit into the model.
    text_view = window.scroll("left").documentView()
    text_view.insertText_replacementRange_("!", (text_view.string().length(), 0))
    window.wait_for(lambda: window.runtime.document("left").text.endswith("left end!"), "the edit")
    window.wait_for(lambda: left["save"].isEnabled() and left["undo"].isEnabled(), "the dirty left pane")
    fire(left["save"])
    window.wait_for(lambda: not left["save"].isEnabled(), "the save")
    assert left_path.read_text(encoding="utf-8").endswith("left end!")
    assert str(left["title"].stringValue()) == "Left · left.txt"

    # Opening another file replaces the editor, so its undo history starts empty.
    other = tmp_path / "other.txt"
    other.write_text("Header 🚀\nright start\nunchanged\nright end", encoding="utf-8")
    first_editor = window.scroll("left")
    answers["open"] = other
    fire(left["open"])
    window.wait_for(lambda: window.status() == "Files match", "the reopened comparison")
    assert window.scroll("left") is not first_editor
    assert window.text("left") == window.text("right").replace("\r\n", "\n")
    assert not left["undo"].isEnabled() and not controls["next"].isEnabled()
    assert [kind for kind, _ in asked] == ["open"]
    assert window.errors == []


def test_open_failure_shows_a_warning(make_window, dialogs, tmp_path: Path) -> None:
    answers, asked = dialogs
    window = make_window()
    binary = tmp_path / "binary.dat"
    binary.write_bytes(b"\x00\x01")
    answers["open"] = binary
    fire(window.pane_controls("right")["open"])
    window.wait_for(lambda: bool(asked) and asked[-1][0] == "warning", "the warning dialog")
    assert "binary" in asked[-1][1][1]
    assert window.runtime.document("right").path is None


def test_navigation_and_linked_scrolling(make_window) -> None:
    left_lines = [f"line {number}" for number in range(200)]
    right_lines = list(left_lines)
    right_lines[120:120] = [f"inserted {number}" for number in range(10)]
    right_lines[40] = "changed 40"
    window = make_window(samples=("\n".join(left_lines) + "\n", "\n".join(right_lines) + "\n"))
    controls = window.controls()
    window.wait_for(lambda: window.status() == "Change 1 of 2", "the comparison")
    left, right = window.controller("left"), window.controller("right")
    _, gutter, _ = window.editors()
    pump(0.1)
    assert isinstance(gutter.nextResponder(), native._GutterScrollResponder)
    assert gutter.nextResponder().nextResponder() == gutter.superview()
    for side in ("left", "right"):
        scroll = window.scroll(side)
        assert scroll.verticalScroller().scrollerStyle() == AppKit.NSScrollerStyleOverlay

    # Next scrolls both panes to the change, with a little context above it.
    fire(controls["next"])
    window.wait_for(lambda: window.status() == "Change 2 of 2", "navigation")
    pump(0.1)
    assert left.first_visible_line() == 120 - 3
    assert right.first_visible_line() == 120 - 3

    # Scrolling one pane moves the other to the corresponding line, past the insertion.
    left.scroll_to_line(150)
    window.wait_for(lambda: right.first_visible_line() == 160, "the linked scroll")
    right.scroll_to_line(20)
    window.wait_for(lambda: left.first_visible_line() == 20, "the reverse linked scroll")

    # Previous returns both panes to the first change.
    fire(controls["previous"])
    window.wait_for(lambda: window.status() == "Change 1 of 2", "navigation back")
    pump(0.1)
    assert left.first_visible_line() == right.first_visible_line() == 40 - 3
    assert window.errors == []


def test_line_selection_and_gutter_click_select_changes(make_window) -> None:
    window = make_window()
    window.wait_for(lambda: window.status() == "Change 1 of 3", "the comparison")
    surface = window.app.surface
    pump(0.1)

    # Moving the caret into a change selects it.
    text_view = window.scroll("right").documentView()
    offset = len("\n".join(window.text("right").split("\n")[:9])) + 1
    text_view.setSelectedRange_((offset, 0))
    window.wait_for(lambda: window.status() == "Change 3 of 3", "the caret selection")

    # Each change has a connector in the gutter; clicking one selects its change.
    paths = surface.connector_paths()
    assert [index for index, _, _ in paths] == [0, 1, 2]
    _, gutter, _ = window.editors()
    assert surface.gutter is gutter and gutter.layer().sublayers()
    bounds = paths[1][2].bounds()
    assert surface.click_gutter((bounds.origin.x + bounds.size.width / 2,
                                 bounds.origin.y + bounds.size.height / 2))
    window.wait_for(lambda: window.status() == "Change 2 of 3", "the gutter selection")
    assert not surface.click_gutter((-10.0, -10.0))


@pytest.mark.parametrize("gap", [0.001, 0.016, 0.033])
def test_typing_between_renders_keeps_every_keystroke(make_window, gap: float) -> None:
    """Comparisons that lag the keystrokes must not rewrite the editor."""
    window = make_window(samples=("alpha\nbeta\ngamma\n" * 30, "alpha\nBETA\ngamma\n" * 30))
    window.wait_for(lambda: window.status() == "Change 1 of 30", "the first comparison")
    text_view = window.scroll("left").documentView()
    window.root.host.window.makeFirstResponder_(text_view)
    text_view.setSelectedRange_((8, 0))
    typed = "hello world typed fast"
    for character in typed:
        text_view.insertText_replacementRange_(character, (text_view.selectedRange().location, 0))
        pump(gap)
    expected = "alpha\nbe" + typed + "ta\ngamma\n" + "alpha\nbeta\ngamma\n" * 29
    window.wait_for(lambda: window.runtime.document("left").text == expected, "the typed text")
    pump(0.2)
    assert window.text("left") == expected
    assert window.runtime.document("left").text == expected
    assert window.errors == []

    # A change from outside the editor still replaces its text.
    window.wait_for(lambda: window.status() == "Change 1 of 30", "the edited comparison")
    fire(window.controls()["copy_left"])
    window.wait_for(lambda: window.text("left").startswith("alpha\nBETA\n"), "the copied change")
    assert window.runtime.document("left").text == window.text("left")


def test_close_asks_before_discarding_edits(make_window, dialogs) -> None:
    answers, asked = dialogs
    window = make_window()
    native_window = window.root.windows[0]

    window.runtime.edit("right", window.runtime.document("right").generation, "edited\n")
    answers["discard"] = False
    native_window.performClose_(None)
    assert asked == []
    window.wait_for(lambda: len(asked) == 1, "the discard prompt")
    assert native_window.isVisible() and window.runtime.document("right").dirty

    # The Quit menu takes the same close-request route as the title bar.
    application = AppKit.NSApplication.sharedApplication()
    previous_menu = application.mainMenu()
    try:
        quit_target = install_menus(native_window)
        quit_item = application.mainMenu().itemAtIndex_(0).submenu().itemAtIndex_(0)
        answers["discard"] = True
        assert application.sendAction_to_from_(quit_item.action(), quit_target, quit_item)
        window.wait_for(lambda: not native_window.isVisible(), "window close")
    finally:
        application.setMainMenu_(previous_menu)
    assert [kind for kind, _ in asked] == ["discard", "discard"]
    assert "right buffer" in asked[0][1][0]


def test_close_clean_window_without_prompt(make_window, dialogs) -> None:
    _answers, asked = dialogs
    window = make_window()
    native_window = window.root.windows[0]
    native_window.performClose_(None)
    window.wait_for(lambda: not native_window.isVisible(), "window close")
    assert asked == []


def test_linked_line_maps_across_changes() -> None:
    hunks = (Hunk("replace", 2, 4, 2, 6), Hunk("delete", 10, 12, 12, 12))
    assert linked_line(hunks, "left", 0) == 0
    assert linked_line(hunks, "left", 3) == 4
    assert linked_line(hunks, "left", 7) == 9
    assert linked_line(hunks, "left", 11) == 12
    assert linked_line(hunks, "left", 20) == 20
    assert linked_line(hunks, "right", 5) == 3
    assert linked_line((), "right", 5) == 5


@pytest.mark.parametrize("mode", ["transactional", "direct"])
def test_launcher_smoke_run_quits_by_itself(mode: str) -> None:
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYROLYZE_RUNTIME_MODE": mode,
           "PYTHONPATH": os.pathsep.join(filter(None, (str(root / "src"), os.environ.get("PYTHONPATH"))))}
    result = subprocess.run(
        [sys.executable, "-m", "grip_file_compare_appkit_demo.main", "--smoke-seconds", "1"],
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "error" not in result.stderr.lower(), result.stderr


@pytest.mark.skipif(os.environ.get("PYROLYZE_RUNTIME_MODE") == "direct", reason="already in Direct Mode")
def test_editing_flows_in_direct_mode() -> None:
    """Run the interaction tests again with the runtime in Direct Mode."""
    env = {**os.environ, "PYROLYZE_RUNTIME_MODE": "direct"}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__,
         "-k", "open_navigate or linked_scrolling or gutter_click or typing_between or test_close_"],
        env=env, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "8 passed" in result.stdout, result.stdout
