"""Drive the Tk edition through its native controls."""

from asyncio import Event
from collections.abc import AsyncIterator, Callable
import os
import subprocess
import sys
from time import monotonic, sleep

import pytest


def test_native_tabs_and_scoped_demo_values(
    monkeypatch: pytest.MonkeyPatch, real_http_requests: list[str],
) -> None:
    tk = pytest.importorskip("tkinter")
    pytest.importorskip("pyrolyze_tk", reason="the Tk demo requires the tk extra")
    from tkinter import ttk

    from pyrolyze_tk.native_host import create_host

    try:
        probe = create_host()
    except tk.TclError as error:
        if "display" in str(error).lower() or "can't find package tk" in str(error).lower():
            pytest.skip(f"Tk cannot open a native window: {error}")
        raise
    probe.close()

    import websockets

    from grip_py_demo.shared import cointaps
    from grip_pyrolyze_tk_demo.main import build_app_host
    from pyrolyze.runtime import DirectRenderContext, RenderContext, is_direct_mode

    unexpected_connections: list[str] = []

    def refuse_websocket(url: str, *_args: object, **_kwargs: object) -> None:
        unexpected_connections.append(url)
        raise RuntimeError("Tk demo tests must not open real websockets")

    alternate_price = 4321.25
    alternate_products: list[str | None] = []

    async def binance_stream(product: str | None, cancel_event: Event) -> AsyncIterator[cointaps.CoinTick]:
        alternate_products.append(product)
        yield cointaps.CoinTick(alternate_price, 12.0, "Binance", "streaming", None)
        await cancel_event.wait()

    monkeypatch.setattr(websockets, "connect", refuse_websocket)
    monkeypatch.setattr(cointaps, "_binance_stream", binance_stream)
    host, ctx, runtime = build_app_host()
    if is_direct_mode():
        assert isinstance(ctx, DirectRenderContext)
    else:
        assert isinstance(ctx, RenderContext)
    try:
        host.show()
        window = host.root

        def find(widget_id: str, parent: tk.Misc = window) -> tk.Widget | None:
            for child in parent.winfo_children():
                if getattr(child, "grip_demo_id", None) == widget_id:
                    return child
                match = find(widget_id, child)
                if match is not None:
                    return match
            return None

        def wait_for(condition: Callable[[], bool], description: str) -> None:
            deadline = monotonic() + 5
            while not condition():
                if monotonic() >= deadline:
                    pytest.fail(description)
                window.update()
                sleep(0.01)

        def click(widget_id: str) -> None:
            wait_for(lambda: find(widget_id) is not None, f"Missing Tk button {widget_id}")
            button = find(widget_id)
            assert isinstance(button, ttk.Button)
            button.invoke()

        def label(widget_id: str) -> str:
            widget = find(widget_id)
            if widget is None:
                return ""
            assert isinstance(widget, ttk.Label)
            return str(widget.cget("text"))

        def combobox(widget_id: str) -> ttk.Combobox:
            combo = find(widget_id)
            assert isinstance(combo, ttk.Combobox)
            return combo

        def select(widget_id: str, option: str) -> None:
            combo = combobox(widget_id)
            combo.set(option)
            combo.event_generate("<<ComboboxSelected>>")

        def coin_price(column: str) -> float:
            _, dollar, amount = label(f"coins:{column}:price").partition("$")
            return float(amount.replace(",", "")) if dollar else 0.0

        assert runtime.get_tab() == "overview"
        click("overview:clock")
        click("clock:increment")
        wait_for(
            lambda: runtime.get_count() == 2 and label("clock:time").startswith("Time:"),
            "Increment did not expose the clock at an even count",
        )
        click("clock:decrement")
        wait_for(
            lambda: runtime.get_count() == 1 and find("clock:hidden") is not None,
            "Decrement did not hide the clock at an odd count",
        )

        entry = find("clock:description")
        assert isinstance(entry, ttk.Entry)
        entry.focus_force()
        window.update()
        original = entry.get()
        middle = len(original) // 2
        entry.icursor(middle)
        entry.event_generate("<KeyPress>", keysym="x")
        runtime.tick()
        wait_for(lambda: runtime.get_description() == (original[:middle] + "X" + original[middle:]),
                 "The first keystroke did not reach Grip before key release")
        for character in "yz":
            entry.event_generate("<KeyPress>", keysym=character)
        draft = original[:middle] + "xyz" + original[middle:]
        wait_for(lambda: label("description:stored") == f"Stored value: {draft.upper()}",
                 "The latest draft did not reach Grip")
        assert entry.get() == draft and entry.index("insert") == middle + 3
        entry.event_generate("<Return>")
        assert entry.get() == draft.upper()

        click("tabs:calc")
        for key in ("2", "+", "3", "="):
            click(f"calc:button:{key}")
        wait_for(lambda: label("calc:display") == "5", "Calculator buttons did not display the result")
        assert runtime.get_tab() == "calc"

        click("tabs:weather")
        click("weather:provider:mock")
        wait_for(lambda: label("weather:provider:label").endswith("mock"), "Mock weather was not selected")
        initial_b = runtime.get_weather_location("B")
        target = next(location for location in runtime.location_options if location not in {
            runtime.get_weather_location("A"), initial_b,
        })
        select("weather:A:locations", target)
        wait_for(lambda: target in label("weather:A:location"), "Column A did not show the new weather location")
        assert initial_b in label("weather:B:location")
        assert runtime.get_weather_location("A") == target
        assert runtime.get_weather_location("B") == initial_b
        for column in ("A", "B"):
            wait_for(
                lambda: runtime.get_weather_snapshot(column).temp_c is not None
                and any(char.isdigit() for char in label(f"weather:{column}:temp")),
                f"Column {column} did not receive mock weather",
            )

        click("tabs:coins")
        wait_for(
            lambda: all(coin_price(column) > 0 for column in ("A", "B")),
            "Both mock coin streams did not produce prices",
        )
        scopes = runtime.coins
        assert scopes is not None
        for column in ("A", "B"):
            assert combobox(f"coins:{column}:source").get() == "MockCoin"
        assert combobox("coins:A:product").get() == "BTC-USD"
        assert combobox("coins:B:product").get() == "ETH-USD"
        btc_price = coin_price("A")
        select("coins:A:product", "SOL-USD")
        wait_for(
            lambda: 0 < coin_price("A") < btc_price / 100,
            "Column A did not show a price for the new coin",
        )
        assert combobox("coins:B:product").get() == "ETH-USD"
        select("coins:A:source", "Binance")
        wait_for(lambda: coin_price("A") == alternate_price, "Column A did not switch to the alternate source")
        assert alternate_products == ["SOL-USD"]
        assert combobox("coins:A:product").get() == "SOL-USD"
        assert combobox("coins:B:source").get() == "MockCoin"
        assert combobox("coins:B:product").get() == "ETH-USD"
        assert 0 < coin_price("B") < alternate_price
        consumers = [context.get_grip_consumer_context() for context in scopes.contexts.values()]
        click("tabs:overview")
        wait_for(lambda: runtime.coins is None, "Leaving Coins did not release the scoped streams")
        assert scopes.contexts == {}
        for consumer in consumers:
            assert consumer.get_live_drip_for_grip(scopes.grips.COIN_PRICE_USD) is None

        click("tabs:coins")
        wait_for(
            lambda: all(coin_price(column) > 0 for column in ("A", "B")),
            "Revisiting Coins did not start fresh mock streams",
        )
        assert runtime.coins is not scopes
        for column, product in (("A", "BTC-USD"), ("B", "ETH-USD")):
            assert combobox(f"coins:{column}:source").get() == "MockCoin"
            assert combobox(f"coins:{column}:product").get() == product
        assert coin_price("A") > btc_price / 2
        assert alternate_products == ["SOL-USD"]

        click("tabs:clock")
        click("header:inspector")
        wait_for(lambda: "grip_inspector" in window.children, "Inspector did not open")
        notebook = window.nametowidget("grip_inspector.sections")
        assert isinstance(notebook, ttk.Notebook)
        assert [notebook.tab(tab, "text") for tab in notebook.tabs()] == ["Live GRIP graph", "Example source"]
        tree = notebook.nametowidget("graph.body.tree")
        assert isinstance(tree, ttk.Treeview) and tree.get_children()
        notebook.select(notebook.nametowidget("source"))
        source = notebook.nametowidget("source.code")
        assert isinstance(source, tk.Text)
        rendered_source = source.get("1.0", "end")
        assert "def clock_panel" in rendered_source and "Tk.CTtkEntry" in rendered_source
    finally:
        ctx.close_app_contexts()

    assert real_http_requests == []
    assert unexpected_connections == []


def test_native_tabs_and_scoped_demo_values_direct_mode() -> None:
    if os.environ.get("PYROLYZE_RUNTIME_MODE") == "direct":
        pytest.skip("already running in direct mode")
    env = dict(os.environ)
    env["PYROLYZE_RUNTIME_MODE"] = "direct"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", __file__, "-k", "test_native_tabs_and_scoped_demo_values and not direct_mode"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"Direct Mode Tk demo subprocess failed (rc={proc.returncode})\n"
        f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
    )
