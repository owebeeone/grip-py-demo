#@pyrolyze
"""PyRolyze UI for the GRIP demo runtime."""

from __future__ import annotations

from datetime import datetime
from functools import partial

from PySide6.QtCore import Qt as QtCore
from PySide6.QtWidgets import QBoxLayout

from grip_pyrolyze import push_grip_context, use_grip
from pyrolyze.api import MISSING, keyed, mount, pyrolyze, use_memo, use_state
from pyrolyze.windows import Window, child_windows
from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt

from .coin_scopes import COIN_PRODUCTS, COIN_SOURCE_LABELS, push_coin_scope, set_coin_product, set_coin_source
from .demo_runtime import DemoRuntime
from .grips import CoinGrips
from .guides import GUIDES
from .inspection import DemoInspector
from .source_view import page_source
from .panel_host import PANELS_AVAILABLE
from .panels import composite_panels

if PANELS_AVAILABLE:
    from .panel_widgets import PANEL_WIDGETS


def _fmt(value: object) -> str:
    return "-" if value is None else str(value)


@pyrolyze
def app_header(runtime: DemoRuntime) -> None:
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with Qt.CQHBoxLayout(objectName="header:row"):
        Qt.CQLabel(
            "Grip PyRolyze Demo",
            objectName="header:title",
            styleSheet="font-weight: bold; font-size: 16px;",
        )
        Qt.CQLabel(
            f"Sydney temp {_fmt(temp)}°C",
            objectName="header:temp",
        )


@pyrolyze
def tab_bar(runtime: DemoRuntime) -> None:
    current_tab = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    with Qt.CQHBoxLayout(objectName="tabs:row"):
        Qt.CQPushButton(
            "Overview", objectName="tabs:overview", enabled=current_tab != "overview",
            on_clicked=partial(runtime.set_tab, "overview"),
        )
        for tab, title, _try_it, _notice in keyed(GUIDES, key=lambda guide: guide[0]):
            Qt.CQPushButton(
                title, objectName=f"tabs:{tab}", enabled=current_tab != tab,
                on_clicked=partial(runtime.set_tab, tab),
            )


@pyrolyze
def overview_panel(runtime: DemoRuntime) -> None:
    with Qt.CQVBoxLayout(objectName="overview:panel"):
        Qt.CQLabel("Explore reactive data flow with GRIP", objectName="overview:title")
        Qt.CQLabel(
            "See how values, actions, async providers, and streams fit into a context graph.",
            wordWrap=True,
        )
        for tab, title, try_it, notice in keyed(GUIDES, key=lambda guide: guide[0]):
            with Qt.CQGroupBox(title):
                with Qt.CQVBoxLayout():
                    Qt.CQLabel(f"Try: {try_it}", wordWrap=True)
                    Qt.CQLabel(f"Notice: {notice}", wordWrap=True)
                    Qt.CQPushButton(
                        f"Explore {title}", objectName=f"overview:{tab}",
                        on_clicked=partial(runtime.set_tab, tab),
                    )
        Qt.CQLabel(
            "Use Show Graph to follow providers and values, View Code to read the current example, "
            "or Dump Graph to save a snapshot.", wordWrap=True,
        )


@pyrolyze
def example_guide(tab: str) -> None:
    with Qt.CQVBoxLayout(objectName="example:guide"):
        for key, title, try_it, notice in keyed(GUIDES, key=lambda guide: guide[0]):
            if key == tab:
                Qt.CQLabel(title)
                Qt.CQLabel(f"Try: {try_it}", wordWrap=True)
                Qt.CQLabel(f"Notice: {notice}", wordWrap=True)


@pyrolyze
def clock_value(runtime: DemoRuntime) -> None:
    current_time = use_grip(runtime.grips.CURRENT_TIME, runtime.main_context)
    if isinstance(current_time, datetime):
        Qt.CQLabel(f"Time: {current_time:%H:%M:%S}", objectName="clock:time")


@pyrolyze
def description_editor(runtime: DemoRuntime) -> None:
    context = runtime.description_context
    description = use_grip(runtime.grips.DESCRIPTION, context)
    slug = use_grip(runtime.grips.DESCRIPTION_SLUG, context)
    stats = use_grip(runtime.grips.DESCRIPTION_STATS, context)
    with Qt.CQGroupBox("Text & derived values"):
        with Qt.CQVBoxLayout():
            Qt.CQLabel("Description")
            Qt.CQLineEdit(
                objectName="clock:description",
                accessibleName="Description",
            )
            Qt.CQLabel(f"Stored value: {description or '—'}", objectName="description:stored")
            Qt.CQLabel(f"Computed slug: {slug or '—'}", objectName="description:slug")
            Qt.CQLabel(f"Text statistics: {stats or '—'}", objectName="description:stats")


@pyrolyze
def clock_panel(runtime: DemoRuntime) -> None:
    page_size = use_grip(runtime.grips.PAGE_SIZE, runtime.main_context)
    count_value = use_grip(runtime.grips.COUNT, runtime.main_context)
    count = int(count_value or 0)

    with Qt.CQVBoxLayout(objectName="clock:panel"):
        if count % 2 == 0:
            clock_value(runtime)
        else:
            Qt.CQLabel("Count is odd - no time", objectName="clock:hidden")
        Qt.CQLabel(f"Page size: {_fmt(page_size)}", objectName="clock:page_size")
        with Qt.CQHBoxLayout(objectName="clock:count_row"):
            Qt.CQPushButton("-", objectName="clock:decrement", on_clicked=runtime.decrement_count)
            Qt.CQLineEdit(
                objectName="clock:count", accessibleName="Count",
            )
            Qt.CQPushButton("+", objectName="clock:increment", on_clicked=runtime.increment_count)
        description_editor(runtime)


@pyrolyze
def calculator_panel(runtime: DemoRuntime) -> None:
    display_value = use_grip(runtime.grips.CALC_DISPLAY, runtime.main_context)
    display = display_value or "0"
    with Qt.CQVBoxLayout(objectName="calc:panel"):
        Qt.CQLabel(
            str(display),
            objectName="calc:display",
            styleSheet="font-family: monospace; font-size: 20px; padding: 8px; border: 1px solid #ccc;",
        )
        rows = (
            (("7", lambda: runtime.press_digit(7)), ("8", lambda: runtime.press_digit(8)), ("9", lambda: runtime.press_digit(9)), ("/", lambda: runtime.press_operator("/"))),
            (("4", lambda: runtime.press_digit(4)), ("5", lambda: runtime.press_digit(5)), ("6", lambda: runtime.press_digit(6)), ("*", lambda: runtime.press_operator("*"))),
            (("1", lambda: runtime.press_digit(1)), ("2", lambda: runtime.press_digit(2)), ("3", lambda: runtime.press_digit(3)), ("-", lambda: runtime.press_operator("-"))),
            (("0", lambda: runtime.press_digit(0)), ("C", runtime.press_clear), ("=", runtime.press_equals), ("+", lambda: runtime.press_operator("+"))),
        )
        for row_index, row in keyed(enumerate(rows), key=lambda item: item[0]):
            _ = row_index
            with Qt.CQHBoxLayout(objectName=f"calc:row:{row_index}"):
                for label, callback in keyed(row, key=lambda item: item[0]):
                    Qt.CQPushButton(
                        label,
                        objectName=f"calc:button:{label}",
                        on_clicked=callback,
                    )


@pyrolyze
def weather_column(runtime: DemoRuntime, column: str, title: str) -> None:
    ctx = runtime.column_contexts[column]
    location = use_grip(runtime.weather_grips.WEATHER_LOCATION, ctx)
    geo_label = use_grip(runtime.weather_grips.GEO_LABEL, ctx)
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, ctx)
    humidity = use_grip(runtime.weather_grips.WEATHER_HUMIDITY, ctx)
    wind = use_grip(runtime.weather_grips.WEATHER_WIND_SPEED, ctx)
    wind_dir = use_grip(runtime.weather_grips.WEATHER_WIND_DIR, ctx)
    rain = use_grip(runtime.weather_grips.WEATHER_RAIN_PCT, ctx)
    sunny = use_grip(runtime.weather_grips.WEATHER_SUNNY_PCT, ctx)
    uv = use_grip(runtime.weather_grips.WEATHER_UV_INDEX, ctx)

    with Qt.CQGroupBox(title, objectName=f"weather:{column}:group"):
        with Qt.CQVBoxLayout(objectName=f"weather:{column}:layout"):
            Qt.CQLabel(f"Location: {_fmt(geo_label or location)}", objectName=f"weather:{column}:location")
            Qt.CQComboBox(
                items=runtime.location_options,
                currentText=location or "",
                objectName=f"weather:{column}:locations",
                on_currentTextChanged=lambda next_location: runtime.set_weather_location(column, next_location),
            )
            Qt.CQLabel(f"Temp (°C): {_fmt(temp)}", objectName=f"weather:{column}:temp")
            Qt.CQLabel(f"Humidity (%): {_fmt(humidity)}", objectName=f"weather:{column}:humidity")
            Qt.CQLabel(f"Wind (kph): {_fmt(wind)}", objectName=f"weather:{column}:wind")
            Qt.CQLabel(f"Wind Dir: {_fmt(wind_dir)}", objectName=f"weather:{column}:wind_dir")
            Qt.CQLabel(f"Rain chance (%): {_fmt(rain)}", objectName=f"weather:{column}:rain")
            Qt.CQLabel(f"Sunny (%): {_fmt(sunny)}", objectName=f"weather:{column}:sunny")
            Qt.CQLabel(f"UV Index: {_fmt(uv)}", objectName=f"weather:{column}:uv")


@pyrolyze
def weather_panel(runtime: DemoRuntime) -> None:
    provider_value = use_grip(runtime.grips.WEATHER_PROVIDER_NAME, runtime.main_context)
    provider = provider_value or "meteo"

    with Qt.CQVBoxLayout(objectName="weather:panel"):
        with Qt.CQHBoxLayout(objectName="weather:provider_row"):
            Qt.CQLabel(
                f"Current weather provider: {provider}",
                objectName="weather:provider:label",
            )
            Qt.CQPushButton(
                "Meteo",
                objectName="weather:provider:meteo",
                on_clicked=lambda: runtime.set_weather_provider("meteo"),
            )
            Qt.CQPushButton(
                "Mock",
                objectName="weather:provider:mock",
                on_clicked=lambda: runtime.set_weather_provider("mock"),
            )
        with Qt.CQHBoxLayout(objectName="weather:columns"):
            weather_column(runtime, "A", "Location A")
            weather_column(runtime, "B", "Location B")


def _coin_price(price: float | None) -> str:
    if price is None:
        return "-"
    return f"${price:,.2f}" if price >= 1 else f"${price:,.6f}"


@pyrolyze
def coin_column(column: str) -> None:
    source_tap = use_grip(CoinGrips.COIN_SOURCE_TAP)
    product_tap = use_grip(CoinGrips.COIN_PRODUCT_TAP)
    source = use_grip(CoinGrips.COIN_SOURCE)
    product = use_grip(CoinGrips.COIN_PRODUCT)
    price = use_grip(CoinGrips.COIN_PRICE_USD)
    volume = use_grip(CoinGrips.COIN_VOLUME)
    exchange = use_grip(CoinGrips.COIN_EXCHANGE)
    status = use_grip(CoinGrips.COIN_STATUS)
    updated = use_grip(CoinGrips.COIN_UPDATED_AT)
    with Qt.CQGroupBox(f"Market {column}"):
        with Qt.CQVBoxLayout():
            Qt.CQLabel("Source")
            Qt.CQComboBox(
                items=tuple(COIN_SOURCE_LABELS.values()),
                currentText=COIN_SOURCE_LABELS.get(source or "mock", "MockCoin"),
                objectName=f"coins:{column}:source",
                on_currentTextChanged=partial(set_coin_source, source_tap),
            )
            Qt.CQLabel("Product")
            Qt.CQComboBox(
                items=COIN_PRODUCTS, currentText=product or "", objectName=f"coins:{column}:product",
                on_currentTextChanged=partial(set_coin_product, product_tap),
            )
            Qt.CQLabel(f"Price (USD): {_coin_price(price)}", objectName=f"coins:{column}:price")
            Qt.CQLabel(f"Volume: {f'{volume:,.2f}' if volume is not None else '-'}")
            Qt.CQLabel(f"Exchange: {_fmt(exchange)}")
            Qt.CQLabel(f"Status: {_fmt(status)}")
            Qt.CQLabel(f"Updated: {updated:%H:%M:%S}" if isinstance(updated, datetime) else "Updated: -")


@pyrolyze
def coin_panel() -> None:
    with Qt.CQHBoxLayout(objectName="coins:panel"):
        push_coin_scope("A", coin_column)
        push_coin_scope("B", coin_column)


@pyrolyze
def example_page(runtime: DemoRuntime) -> None:
    current_tab_value = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    current_tab = current_tab_value or "overview"

    app_header(runtime)
    tab_bar(runtime)
    if current_tab == "overview":
        overview_panel(runtime)
    else:
        example_guide(current_tab)
        if current_tab == "clock":
            clock_panel(runtime)
        elif current_tab == "calc":
            calculator_panel(runtime)
        elif current_tab == "panels":
            with Qt.CQWidget():
                with Qt.CQVBoxLayout():
                    composite_panels(runtime, PANEL_WIDGETS)
        elif current_tab == "weather":
            weather_panel(runtime)
        elif current_tab == "coins" and runtime.coins is not None:
            push_grip_context(runtime.coins.name, coin_panel)


@pyrolyze
def inspector_toolbar(inspector: DemoInspector, mode: str | None, set_mode) -> None:
    with Qt.CQHBoxLayout(objectName="inspector:toolbar"):
        Qt.CQPushButton(
            "Hide Graph" if mode == "graph" else "Show Graph",
            objectName="inspector:graph", focusPolicy=QtCore.FocusPolicy.TabFocus,
            on_clicked=partial(set_mode, None if mode == "graph" else "graph"),
        )
        Qt.CQPushButton(
            "Hide Code" if mode == "code" else "View Code",
            objectName="inspector:code", focusPolicy=QtCore.FocusPolicy.TabFocus,
            on_clicked=partial(set_mode, None if mode == "code" else "code"),
        )
        Qt.CQPushButton(
            "Dump Graph", objectName="inspector:dump", focusPolicy=QtCore.FocusPolicy.TabFocus,
            on_clicked=inspector.dump_graph,
        )


@pyrolyze
def source_inspector(runtime: DemoRuntime) -> None:
    tab = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    Qt.CQPlainTextEdit(
        MISSING, plainText=page_source(tab or "overview"), readOnly=True,
        objectName="inspector:source", accessibleName="Current example source",
    )


@pyrolyze
def inspector_window(inspector: DemoInspector, mode: str | None, set_mode) -> None:
    if mode is not None:
        with Window(
            "Live GRIP graph" if mode == "graph" else "Example source",
            width=900, height=520, min_width=560, min_height=300,
            on_mount=inspector.prepare_inspector, on_close_requested=lambda: set_mode(None),
        ):
            if mode == "graph":
                Qt.CQWidget(on_mount=inspector.attach_graph, on_unmount=inspector.detach_graph)
            else:
                source_inspector(inspector.runtime)


@pyrolyze
def grip_pyrolyze_demo_app(runtime: DemoRuntime) -> None:
    mode, set_mode = use_state(None)
    inspector = use_memo(lambda: DemoInspector(runtime), deps=(runtime,))
    with Window(
        "Grip PyRolyze Demo", width=980, height=680, min_width=980, min_height=680,
        on_mount=inspector.attach_window,
    ):
        with Qt.CQWidget(objectName="demo:central_widget"):
            with Qt.CQBoxLayout(QBoxLayout.Direction.TopToBottom):
                example_page(runtime)
                inspector_toolbar(inspector, mode, set_mode)
        with mount(child_windows):
            inspector_window(inspector, mode, set_mode)
