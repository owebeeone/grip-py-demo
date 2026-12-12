#@pyrolyze
"""The shared GRIP demo runtime displayed through native Tk widgets."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import partial

from grip_pyrolyze import push_grip_context, use_grip
from pyrolyze.api import keyed, mount, pyrolyze
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

from grip_pyrolyze_demo.coin_scopes import (
    COIN_PRODUCTS, COIN_SOURCE_LABELS, push_coin_scope, set_coin_product, set_coin_source,
)
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import CoinGrips
from grip_pyrolyze_demo.guides import GUIDES
from grip_pyrolyze_demo.panel_host import PANELS_AVAILABLE
from grip_pyrolyze_demo.panels import composite_panels

from .bindings import bind_choice, bind_editor, identify_widget

if PANELS_AVAILABLE:
    from .panel_widgets import PANEL_WIDGETS


_TABS = (("overview", "Overview"), *((tab, title) for tab, title, _try_it, _notice in GUIDES))
_KEYPAD = (("7", "8", "9", "/"), ("4", "5", "6", "*"), ("1", "2", "3", "-"), ("0", "C", "=", "+"))


def _fmt(value: object) -> str:
    return "—" if value is None else str(value)


def _coin_price(price: float | None) -> str:
    if price is None:
        return "—"
    return f"${price:,.2f}" if price >= 1 else f"${price:,.6f}"


def _calculator_key(runtime: DemoRuntime, key: str) -> None:
    if key.isdigit():
        runtime.press_digit(int(key))
    elif key == "=":
        runtime.press_equals()
    elif key == "C":
        runtime.press_clear()
    else:
        runtime.press_operator(key)


@pyrolyze
def app_header(runtime: DemoRuntime, open_inspector: Callable[[], None]) -> None:
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with Tk.CTtkFrame():
        with mount(Tk.mounts.pack(side="left")):
            Tk.CTtkLabel(
                text="GRIP PyRolyze Demo", font=("TkDefaultFont", 17, "bold"),
                on_mount=partial(identify_widget, "header:title"),
            )
        with mount(Tk.mounts.pack(side="right")):
            Tk.CTtkButton(
                text="Inspector", on_command=open_inspector,
                on_mount=partial(identify_widget, "header:inspector"),
            )
        with mount(Tk.mounts.pack(side="right", padx=12)):
            Tk.CTtkLabel(
                text=f"Sydney temp {_fmt(temp)}°C",
                on_mount=partial(identify_widget, "header:temp"),
            )


@pyrolyze
def tab_bar(runtime: DemoRuntime, current_tab: str) -> None:
    with Tk.CTtkFrame():
        with mount(Tk.mounts.pack(side="left", padx=(0, 4))):
            for tab, title in keyed(_TABS, key=lambda item: item[0]):
                Tk.CTtkButton(
                    text=title, state="disabled" if current_tab == tab else "normal",
                    on_command=partial(runtime.set_tab, tab),
                    on_mount=partial(identify_widget, f"tabs:{tab}"),
                )


@pyrolyze
def overview_panel(runtime: DemoRuntime) -> None:
    with Tk.CTtkFrame(on_mount=partial(identify_widget, "overview:panel")):
        with mount(Tk.mounts.pack(fill="x", pady=(0, 8))):
            Tk.CTtkLabel(
                text="Explore reactive data flow with GRIP", font=("TkDefaultFont", 13, "bold"),
                on_mount=partial(identify_widget, "overview:title"),
            )
            Tk.CTtkLabel(
                text="See how values, actions, async providers, and streams fit into a context graph.",
                wraplength=720,
            )
            for tab, title, try_it, notice in keyed(GUIDES, key=lambda guide: guide[0]):
                with Tk.CLabelFrame(text=title, padx=9, pady=5):
                    with mount(Tk.mounts.pack(fill="x")):
                        Tk.CTtkLabel(text=f"Try: {try_it}", wraplength=720)
                        Tk.CTtkLabel(text=f"Notice: {notice}", wraplength=720)
                        Tk.CTtkButton(
                            text=f"Explore {title}", on_command=partial(runtime.set_tab, tab),
                            on_mount=partial(identify_widget, f"overview:{tab}"),
                        )


@pyrolyze
def example_guide(tab: str) -> None:
    with Tk.CTtkFrame():
        with mount(Tk.mounts.pack(fill="x")):
            for key, title, try_it, notice in keyed(GUIDES, key=lambda guide: guide[0]):
                if key == tab:
                    Tk.CTtkLabel(text=title, font=("TkDefaultFont", 13, "bold"))
                    Tk.CTtkLabel(text=f"Try: {try_it}", wraplength=720)
                    Tk.CTtkLabel(text=f"Notice: {notice}", wraplength=720)


@pyrolyze
def clock_value(runtime: DemoRuntime) -> None:
    current_time = use_grip(runtime.grips.CURRENT_TIME, runtime.main_context)
    if isinstance(current_time, datetime):
        Tk.CTtkLabel(
            text=f"Time: {current_time:%H:%M:%S}",
            on_mount=partial(identify_widget, "clock:time"),
        )


@pyrolyze
def description_editor(runtime: DemoRuntime) -> None:
    context = runtime.description_context
    description = use_grip(runtime.grips.DESCRIPTION, context)
    slug = use_grip(runtime.grips.DESCRIPTION_SLUG, context)
    stats = use_grip(runtime.grips.DESCRIPTION_STATS, context)
    with Tk.CLabelFrame(text="Text & derived values", padx=9, pady=7):
        with mount(Tk.mounts.pack(fill="x", pady=2)):
            Tk.CTtkLabel(text="Description")
            Tk.CTtkEntry(
                text=runtime.description_input.value_for_model(description or ""),
                on_mount=partial(
                    bind_editor, "clock:description", runtime.edit_description, runtime.finish_description_edit,
                ),
            )
            Tk.CTtkLabel(
                text=f"Stored value: {description or '—'}", on_mount=partial(identify_widget, "description:stored"),
            )
            Tk.CTtkLabel(
                text=f"Computed slug: {slug or '—'}", on_mount=partial(identify_widget, "description:slug"),
            )
            Tk.CTtkLabel(
                text=f"Text statistics: {stats or '—'}", on_mount=partial(identify_widget, "description:stats"),
            )


@pyrolyze
def clock_panel(runtime: DemoRuntime) -> None:
    page_size = use_grip(runtime.grips.PAGE_SIZE, runtime.main_context)
    count = int(use_grip(runtime.grips.COUNT, runtime.main_context) or 0)
    with Tk.CTtkFrame(on_mount=partial(identify_widget, "clock:panel")):
        with mount(Tk.mounts.pack(fill="x", pady=3)):
            if count % 2 == 0:
                clock_value(runtime)
            else:
                Tk.CTtkLabel(
                    text="Count is odd - no time", on_mount=partial(identify_widget, "clock:hidden"),
                )
            Tk.CTtkLabel(text=f"Page size: {_fmt(page_size)}", on_mount=partial(identify_widget, "clock:page_size"))
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="left", padx=(0, 4))):
                    Tk.CTtkButton(
                        text="-", width=4, on_command=runtime.decrement_count,
                        on_mount=partial(identify_widget, "clock:decrement"),
                    )
                    Tk.CTtkEntry(
                        width=13, text=runtime.count_input.value_for_model(str(count)),
                        on_mount=partial(bind_editor, "clock:count", runtime.edit_count, runtime.finish_count_edit),
                    )
                    Tk.CTtkButton(
                        text="+", width=4, on_command=runtime.increment_count,
                        on_mount=partial(identify_widget, "clock:increment"),
                    )
        with mount(Tk.mounts.pack(fill="x", pady=(8, 0))):
            description_editor(runtime)


@pyrolyze
def calculator_panel(runtime: DemoRuntime) -> None:
    display = use_grip(runtime.grips.CALC_DISPLAY, runtime.main_context) or "0"
    with Tk.CTtkFrame(on_mount=partial(identify_widget, "calc:panel")):
        with mount(Tk.mounts.pack(fill="x", pady=(0, 4))):
            Tk.CTtkLabel(
                text=str(display), width=24, anchor="e", padding=8, relief="sunken",
                font=("TkFixedFont", 17), on_mount=partial(identify_widget, "calc:display"),
            )
            for row in keyed(_KEYPAD, key=lambda row: row[0]):
                with Tk.CTtkFrame():
                    with mount(Tk.mounts.pack(side="left", padx=(0, 4))):
                        for key in keyed(row, key=lambda key: key):
                            Tk.CTtkButton(
                                text=key, width=6, on_command=partial(_calculator_key, runtime, key),
                                on_mount=partial(identify_widget, f"calc:button:{key}"),
                            )


@pyrolyze
def weather_column(runtime: DemoRuntime, column: str) -> None:
    ctx = runtime.column_contexts[column]
    grips = runtime.weather_grips
    location = use_grip(grips.WEATHER_LOCATION, ctx)
    geo_label = use_grip(grips.GEO_LABEL, ctx)
    temp = use_grip(grips.WEATHER_TEMP_C, ctx)
    humidity = use_grip(grips.WEATHER_HUMIDITY, ctx)
    wind = use_grip(grips.WEATHER_WIND_SPEED, ctx)
    wind_dir = use_grip(grips.WEATHER_WIND_DIR, ctx)
    rain = use_grip(grips.WEATHER_RAIN_PCT, ctx)
    sunny = use_grip(grips.WEATHER_SUNNY_PCT, ctx)
    uv = use_grip(grips.WEATHER_UV_INDEX, ctx)
    with Tk.CLabelFrame(text=f"Location {column}", padx=10, pady=8):
        with mount(Tk.mounts.pack(fill="x", pady=2)):
            Tk.CTtkLabel(
                text=f"Location: {_fmt(geo_label or location)}",
                on_mount=partial(identify_widget, f"weather:{column}:location"),
            )
            Tk.CCombobox(
                values=runtime.location_options, text=location or "", state="readonly",
                on_mount=partial(bind_choice, f"weather:{column}:locations", partial(runtime.set_weather_location, column)),
            )
            Tk.CTtkLabel(
                text=f"Temp (°C): {_fmt(temp)}",
                on_mount=partial(identify_widget, f"weather:{column}:temp"),
            )
            Tk.CTtkLabel(text=f"Humidity (%): {_fmt(humidity)}")
            Tk.CTtkLabel(text=f"Wind (kph): {_fmt(wind)}")
            Tk.CTtkLabel(text=f"Wind Dir: {_fmt(wind_dir)}")
            Tk.CTtkLabel(text=f"Rain chance (%): {_fmt(rain)}")
            Tk.CTtkLabel(text=f"Sunny (%): {_fmt(sunny)}")
            Tk.CTtkLabel(text=f"UV Index: {_fmt(uv)}")


@pyrolyze
def weather_panel(runtime: DemoRuntime) -> None:
    provider = use_grip(runtime.grips.WEATHER_PROVIDER_NAME, runtime.main_context) or "meteo"
    with Tk.CTtkFrame(on_mount=partial(identify_widget, "weather:panel")):
        with mount(Tk.mounts.pack(fill="x", pady=(0, 8))):
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="left", padx=(0, 6))):
                    Tk.CTtkLabel(
                        text=f"Current weather provider: {provider}",
                        on_mount=partial(identify_widget, "weather:provider:label"),
                    )
                    Tk.CTtkButton(
                        text="Meteo", on_command=partial(runtime.set_weather_provider, "meteo"),
                        on_mount=partial(identify_widget, "weather:provider:meteo"),
                    )
                    Tk.CTtkButton(
                        text="Mock", on_command=partial(runtime.set_weather_provider, "mock"),
                        on_mount=partial(identify_widget, "weather:provider:mock"),
                    )
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="left", fill="both", expand=True, padx=(0, 6))):
                    weather_column(runtime, "A")
                    weather_column(runtime, "B")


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
    with Tk.CLabelFrame(text=f"Market {column}", padx=10, pady=8):
        with mount(Tk.mounts.pack(fill="x", pady=2)):
            Tk.CTtkLabel(text="Source")
            Tk.CCombobox(
                values=tuple(COIN_SOURCE_LABELS.values()),
                text=COIN_SOURCE_LABELS.get(source or "mock", "MockCoin"), state="readonly",
                on_mount=partial(bind_choice, f"coins:{column}:source", partial(set_coin_source, source_tap)),
            )
            Tk.CTtkLabel(text="Product")
            Tk.CCombobox(
                values=COIN_PRODUCTS, text=product or "", state="readonly",
                on_mount=partial(bind_choice, f"coins:{column}:product", partial(set_coin_product, product_tap)),
            )
            Tk.CTtkLabel(
                text=f"Price (USD): {_coin_price(price)}", on_mount=partial(identify_widget, f"coins:{column}:price"),
            )
            Tk.CTtkLabel(text=f"Volume: {volume:,.2f}" if volume is not None else "Volume: —")
            Tk.CTtkLabel(text=f"Exchange: {_fmt(exchange)}")
            Tk.CTtkLabel(
                text=f"Status: {_fmt(status)}", on_mount=partial(identify_widget, f"coins:{column}:status"),
            )
            Tk.CTtkLabel(text=f"Updated: {updated:%H:%M:%S}" if isinstance(updated, datetime) else "Updated: —")


@pyrolyze
def coin_panel() -> None:
    with Tk.CTtkFrame(on_mount=partial(identify_widget, "coins:panel")):
        with mount(Tk.mounts.pack(side="left", fill="both", expand=True, padx=(0, 6))):
            push_coin_scope("A", coin_column)
            push_coin_scope("B", coin_column)


@pyrolyze
def grip_pyrolyze_tk_demo_app(runtime: DemoRuntime, open_inspector: Callable[[], None]) -> None:
    current_tab = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context) or "overview"
    with Tk.CFrame(padx=16, pady=12):
        with mount(Tk.mounts.pack(fill="x", pady=(0, 9))):
            app_header(runtime, open_inspector)
            tab_bar(runtime, current_tab)
            if current_tab == "overview":
                overview_panel(runtime)
            else:
                example_guide(current_tab)
                if current_tab == "clock":
                    clock_panel(runtime)
                elif current_tab == "calc":
                    calculator_panel(runtime)
                elif current_tab == "panels":
                    composite_panels(runtime, PANEL_WIDGETS)
                elif current_tab == "weather":
                    weather_panel(runtime)
                elif current_tab == "coins" and runtime.coins is not None:
                    push_grip_context(runtime.coins.name, coin_panel)
