"""Native tests of the AppKit edition of the GRIP + PyRolyze demo.

Each test mounts the compiled UI with the default native host, drives the
retained controls and runs the AppKit loop to deliver Grip notifications.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="native AppKit")


class Scene:
    """One mounted demo host with helpers to find and drive its native views."""

    def __init__(self, **options) -> None:
        import pyrolyze  # noqa: F401
        from grip_pyrolyze_appkit_demo.host import AppKitDemoHost

        self.quits: list[bool] = []
        options.setdefault("mock", True)
        self.host = AppKitDemoHost(
            on_quit=lambda: self.quits.append(True), **options,
        )
        self.runtime = self.host.runtime

    def close(self) -> None:
        self.host.close()

    def drain(self) -> None:
        from Foundation import NSDate, NSRunLoop

        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.02))

    def wait_for(self, predicate, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() > deadline:
                raise AssertionError("condition not reached")
            self.drain()

    def nodes(self, node=None):
        node = self.host.root.host.node if node is None else node
        yield node
        for child in node.child_nodes:
            yield from self.nodes(child)

    def views(self, kind: str) -> list:
        return [node.mountable for node in self.nodes() if node.spec.kind == kind]

    def texts(self) -> list[str]:
        return [str(view.stringValue()) for view in self.views("paragraph")]

    def has_text(self, prefix: str) -> bool:
        return any(text.startswith(prefix) for text in self.texts())

    def text(self, prefix: str) -> str:
        return next(text for text in self.texts() if text.startswith(prefix))

    def button(self, title: str):
        return next(view for view in self.views("button") if str(view.title()) == title)

    def click(self, title: str) -> None:
        fire(self.button(title))
        self.drain()

    def select_tab(self, title: str) -> None:
        tabs = self.views("segmented")[0]
        labels = [str(tabs.labelForSegment_(index)) for index in range(tabs.segmentCount())]
        tabs.setSelectedSegment_(labels.index(title))
        fire(tabs)
        self.drain()

    def choose(self, popup, title: str) -> None:
        popup.selectItemWithTitle_(title)
        fire(popup)
        self.drain()

    def type_into(self, field, draft: str) -> None:
        from Foundation import NSNotification

        field.setStringValue_(draft)
        field.delegate().controlTextDidChange_(
            NSNotification.notificationWithName_object_("NSControlTextDidChangeNotification", field)
        )
        self.drain()

    def end_editing(self, field) -> None:
        import AppKit
        from Foundation import NSNotificationCenter

        NSNotificationCenter.defaultCenter().postNotificationName_object_(
            AppKit.NSControlTextDidEndEditingNotification, field,
        )
        self.drain()

    def code_text(self) -> str:
        view, = self.views("code_view")
        return str(view.documentView().string())


def fire(control) -> None:
    """Send the control's action as a user interaction would."""
    control.sendAction_to_(control.action(), control.target())


def assert_torn_down(scene: Scene) -> None:
    from grip_pyrolyze_appkit_demo.editors import observed_field_count

    engine = scene.host.root.host.engine
    assert scene.host.root.host.node is None
    assert engine.connections == {} and engine.objects == {} and engine.controllers == {}
    assert observed_field_count() == 0
    assert not scene.host.window.isVisible()
    assert scene.runtime._closed


@pytest.fixture
def scene():
    created = Scene()
    try:
        yield created
    finally:
        created.close()
    assert_torn_down(created)
    assert created.host.errors == []


def test_tab_bar_counter_and_clock(scene: Scene) -> None:
    assert scene.runtime.get_tab() == "overview"
    assert scene.has_text("Explore reactive data flow with GRIP")
    scene.click("Explore Clock & Counter")
    scene.wait_for(lambda: scene.runtime.get_tab() == "clock")
    assert scene.has_text("Count is odd - no time")
    count_field = scene.views("text")[0]
    assert count_field.stringValue() == "1"
    scene.click("+")
    assert scene.runtime.get_count() == 2
    assert count_field.stringValue() == "2"
    assert scene.has_text("Time: ") and not scene.has_text("Count is odd")
    scene.click("-")
    assert scene.has_text("Count is odd - no time")
    scene.select_tab("Calculator")
    assert scene.runtime.get_tab() == "calc"
    assert scene.views("text") == []
    scene.select_tab("Overview")
    assert scene.has_text("See how values")


def test_count_and_description_drafts_commit_when_editing_ends(scene: Scene) -> None:
    scene.select_tab("Clock & Counter")
    count_field, description_field = scene.views("text")
    scene.type_into(count_field, "42")
    assert scene.runtime.get_count() == 42
    # An invalid draft stays in the field until editing ends.
    scene.type_into(count_field, "4x")
    assert scene.runtime.get_count() == 42
    assert count_field.stringValue() == "4x"
    scene.end_editing(count_field)
    assert count_field.stringValue() == "42"
    assert scene.has_text("Time: ")

    scene.type_into(description_field, "edit this middle")
    assert scene.text("Stored value:") == "Stored value: EDIT THIS MIDDLE"
    # The derived values are computed by a GRIP function tap and may arrive later.
    scene.wait_for(lambda: scene.text("Computed slug:") == "Computed slug: edit-this-middle")
    scene.wait_for(lambda: scene.text("Text statistics:") == "Text statistics: 3 words · 16 characters")
    assert description_field.stringValue() == "edit this middle"
    scene.end_editing(description_field)
    assert description_field.stringValue() == "EDIT THIS MIDDLE"
    # The same native fields are retained across the edits.
    assert scene.views("text") == [count_field, description_field]


def test_calculator_buttons_drive_the_shared_display(scene: Scene) -> None:
    scene.select_tab("Calculator")
    display = next(view for view in scene.views("paragraph") if view.stringValue() == "0")
    for key in ("7", "8", "*", "2", "="):
        scene.click(key)
    assert scene.runtime.get_calc_display() == "156"
    assert display.stringValue() == "156"
    scene.click("C")
    assert display.stringValue() == "0"


def test_weather_locations_and_provider_switch(scene: Scene) -> None:
    scene.select_tab("Weather")
    assert scene.has_text("Current weather provider: mock")
    location_a, location_b = scene.views("popup")
    assert location_a.titleOfSelectedItem() == "Sydney"
    assert location_b.titleOfSelectedItem() == "Melbourne"
    temp_before = scene.text("Temp (°C):")
    assert temp_before != "Temp (°C): -"
    scene.choose(location_a, "Paris")
    assert scene.runtime.get_weather_location("A") == "Paris"
    assert location_a.titleOfSelectedItem() == "Paris"
    assert scene.views("popup") == [location_a, location_b]

    provider = scene.views("segmented")[1]
    provider.setSelectedSegment_(0)
    fire(provider)
    scene.drain()
    assert scene.runtime.get_weather_provider() == "meteo"
    assert scene.has_text("Current weather provider: meteo")

    # Meteo results arrive from the (stubbed) fetch worker and publish on a tick.
    def fetched() -> bool:
        scene.runtime.tick_weather(1)
        scene.drain()
        return scene.text("Location: ") == "Location: Paris" and scene.text("Temp (°C):") != "Temp (°C): -"

    scene.wait_for(fetched)
    header = scene.text("Sydney temp")
    assert header != "Sydney temp -°C"


def test_coin_streams_publish_from_worker_threads(scene: Scene) -> None:
    scene.select_tab("Coins")
    assert scene.runtime.coins is not None
    source_a, product_a, source_b, product_b = scene.views("popup")
    assert product_a.titleOfSelectedItem() == "BTC-USD"
    assert product_b.titleOfSelectedItem() == "ETH-USD"
    scene.wait_for(lambda: scene.texts().count("Status: streaming") == 2)
    assert all(text != "Price (USD): -" for text in scene.texts() if text.startswith("Price"))
    scene.choose(product_b, "SOL-USD")
    assert product_b.titleOfSelectedItem() == "SOL-USD"
    assert product_a.titleOfSelectedItem() == "BTC-USD"
    scene.wait_for(lambda: scene.texts().count("Status: streaming") == 2)
    scene.select_tab("Overview")
    scene.drain()
    # The scopes are released only after the render that removed their viewers.
    assert scene.runtime.coins is None
    assert scene.views("popup") == []


def test_inspector_graph_code_and_dump(scene: Scene, tmp_path: Path) -> None:
    target = tmp_path / "graph.json"
    scene.host.services.choose_save_path = lambda: str(target)
    scene.host.show()
    scene.drain()
    main = scene.host.window
    size = main.contentView().frame().size
    page = scene.host.view
    scene.click("Show Graph")
    inspector, = main.childWindows()
    assert inspector.isVisible()
    assert scene.views("code_view")[0].window() == inspector
    assert scene.host.view == page and main.contentView().frame().size == size
    assert scene.button("Hide Graph")
    graph = scene.code_text()
    assert "Provider ClockTap" in graph and "Consumer Grip(CurrentTab)" in graph
    assert any(" contexts · " in text and " providers · " in text for text in scene.texts())
    scene.click("View Code")
    assert scene.button("Show Graph") and scene.button("Hide Code")
    assert "def overview_panel" in scene.code_text()
    scene.select_tab("Calculator")
    assert "def calculator_panel" in scene.code_text()
    assert "class CalculatorTap" in scene.code_text()
    assert scene.views("code_view")[0].window() == inspector
    inspector.performClose_(None)
    scene.wait_for(lambda: not main.childWindows())
    assert scene.button("View Code") and scene.button("Show Graph")
    assert scene.views("code_view") == []
    assert main.isVisible() and not scene.quits
    scene.click("Show Graph")
    assert scene.views("code_view")[0].window().isVisible()
    scene.click("Hide Graph")
    assert not main.childWindows()
    scene.click("Dump Graph")
    dump = json.loads(target.read_text())
    assert dump["nodes"]["contexts"]


def test_closing_the_window_tears_down_and_quits() -> None:
    from AppKit import NSDate, NSRunLoop

    scene = Scene(initial_tab="clock")
    try:
        assert scene.runtime.get_tab() == "clock"
        scene.host.show()
        scene.drain()
        scene.click("Show Graph")
        inspector, = scene.host.window.childWindows()
        scene.host.window.performClose_(None)
        deadline = time.monotonic() + 5
        while not scene.host.closed and time.monotonic() < deadline:
            NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))
        assert scene.host.closed
        assert not inspector.isVisible()
        assert scene.quits == [True]
    finally:
        scene.close()
    assert_torn_down(scene)
    assert scene.host.errors == []


def run_direct_scenario() -> None:
    """Drive tabs, editing, the calculator and the coin streams; also used in Direct Mode."""
    from pyrolyze.runtime import DirectRenderContext, is_direct_mode

    scene = Scene()
    try:
        assert isinstance(scene.host.root.context, DirectRenderContext) == is_direct_mode()
        scene.select_tab("Clock & Counter")
        scene.click("+")
        assert scene.has_text("Time: ")
        count_field = scene.views("text")[0]
        scene.type_into(count_field, "7")
        scene.end_editing(count_field)
        assert count_field.stringValue() == "7"
        scene.select_tab("Calculator")
        for key in ("9", "-", "4", "="):
            scene.click(key)
        assert scene.has_text("5")
        scene.select_tab("Coins")
        scene.wait_for(lambda: scene.texts().count("Status: streaming") == 2)
        scene.click("Show Graph")
        assert "Provider" in scene.code_text()
        scene.select_tab("Overview")
        assert scene.runtime.coins is None
    finally:
        scene.close()
    assert_torn_down(scene)
    assert scene.host.errors == []


def test_transactional_scenario() -> None:
    run_direct_scenario()


def test_scenario_in_direct_mode() -> None:
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(Path(__file__).parent)!r})
        from test_grip_pyrolyze_appkit_demo import run_direct_scenario
        run_direct_scenario()
    """)
    env = {**os.environ, "PYROLYZE_RUNTIME_MODE": "direct"}
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr


_MAIN_SCRIPT = textwrap.dedent("""
    import sys
    from grip_pyrolyze_demo.demo_runtime import DemoRuntime
    import grip_pyrolyze_appkit_demo.host as host_module
    from grip_pyrolyze_appkit_demo.main import main

    if sys.argv[1] == "error":
        def failing_tick(self):
            raise RuntimeError("injected tick failure")
        DemoRuntime.tick = failing_tick

    close = host_module.AppKitDemoHost.close
    def traced_close(self):
        close(self)
        print("HOST_CLOSED", flush=True)
    host_module.AppKitDemoHost.close = traced_close

    status = main(["--mock", "--smoke-seconds", "2.5"])
    print("MAIN_RETURNED", status, flush=True)
    raise SystemExit(status)
""")


@pytest.mark.parametrize(("mode", "expected_status"), [("clean", 0), ("error", 1)])
def test_main_tears_down_and_reports_ui_errors_in_exit_status(mode: str, expected_status: int) -> None:
    # Quitting must return from the event loop, not terminate the process, so
    # main() closes the host and turns reported UI errors into exit status 1.
    result = subprocess.run(
        [sys.executable, "-c", _MAIN_SCRIPT, mode], capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == expected_status, result.stderr
    assert "HOST_CLOSED" in result.stdout
    assert f"MAIN_RETURNED {expected_status}" in result.stdout
    if mode == "error":
        assert "injected tick failure" in result.stderr
