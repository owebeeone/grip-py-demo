#@pyrolyze
"""PyRolyze AppKit UI for the shared GRIP demo runtime.

The panels mirror ``grip_pyrolyze_demo.ui`` (the Qt edition) and read the same
grips through ``use_grip``; only the widgets differ.
"""

from __future__ import annotations

from datetime import datetime
from functools import partial

from PyObjCTools import AppHelper

from grip_pyrolyze import push_grip_context, use_grip
from grip_pyrolyze_demo.coin_scopes import (
    COIN_PRODUCTS,
    COIN_SOURCE_LABELS,
    push_coin_scope,
    set_coin_product,
    set_coin_source,
)
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import CoinGrips
from grip_pyrolyze_demo.guides import GUIDES, TABS
from grip_pyrolyze_demo.panel_host import PANELS_AVAILABLE
from grip_pyrolyze_demo.panels import composite_panels
from pyrolyze.api import MISSING, keyed, mount, pyrolyze, use_effect, use_state
from pyrolyze.windows import Window, child_windows
from pyrolyze_appkit.generated_library import AppKitUiLibrary as AK

from .editors import finish_editing_handlers
from .inspection import InspectorServices, graph_summary, graph_text, page_source
from .stacking import box_column, fill_column, fill_row, loose, shrinkable, top_row, window_column

if PANELS_AVAILABLE:
    from .panel_widgets import PANEL_WIDGETS


TAB_TITLES = ("Overview", *(guide[1] for guide in GUIDES))
GUIDE_PAIRS = tuple(GUIDES[index:index + 2] for index in range(0, len(GUIDES), 2))
WEATHER_PROVIDERS = ("meteo", "mock")
WEATHER_PROVIDER_TITLES = ("Meteo", "Mock")
WINDOW_TITLE = "Grip PyRolyze Demo (AppKit)"


def _fmt(value: object) -> str:
    return "-" if value is None else str(value)


def _coin_price(price: float | None) -> str:
    if price is None:
        return "-"
    return f"${price:,.2f}" if price >= 1 else f"${price:,.6f}"


def _select_tab(runtime: DemoRuntime, index: int) -> None:
    if 0 <= index < len(TABS):
        runtime.set_tab(TABS[index])


def _select_provider(runtime: DemoRuntime, index: int) -> None:
    if 0 <= index < len(WEATHER_PROVIDERS):
        runtime.set_weather_provider(WEATHER_PROVIDERS[index])


def _calculator_rows(runtime: DemoRuntime):
    digit = runtime.press_digit
    operator = runtime.press_operator
    return (
        (("7", partial(digit, 7)), ("8", partial(digit, 8)), ("9", partial(digit, 9)), ("/", partial(operator, "/"))),
        (("4", partial(digit, 4)), ("5", partial(digit, 5)), ("6", partial(digit, 6)), ("*", partial(operator, "*"))),
        (("1", partial(digit, 1)), ("2", partial(digit, 2)), ("3", partial(digit, 3)), ("-", partial(operator, "-"))),
        (("0", partial(digit, 0)), ("C", runtime.press_clear), ("=", runtime.press_equals), ("+", partial(operator, "+"))),
    )


def _schedule_refresh(seconds: float, bump) -> object:
    """Bump the inspector revision every ``seconds`` until the effect is cleaned up."""
    active = True

    def step() -> None:
        if active:
            bump(lambda revision: revision + 1)
            AppHelper.callLater(seconds, step)

    def stop() -> None:
        nonlocal active
        active = False

    AppHelper.callLater(seconds, step)
    return stop


@pyrolyze
def app_header(runtime: DemoRuntime) -> None:
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with AK.row(spacing=12, on_mount=fill_row):
        AK.paragraph(value="Grip PyRolyze Demo", style="title")
        with mount(AK.mounts.views(stretch=1)):
            AK.view()
        AK.paragraph(value=f"Sydney temp {_fmt(temp)}°C", style="headline", alignment="right")


@pyrolyze
def tab_bar(runtime: DemoRuntime) -> None:
    current_tab = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    selected = TABS.index(current_tab) if current_tab in TABS else 0
    with AK.row(spacing=8, on_mount=fill_row):
        AK.segmented(labels=TAB_TITLES, selected=selected, on_select=partial(_select_tab, runtime))
        with mount(AK.mounts.views(stretch=1)):
            AK.view()


@pyrolyze
def guide_card(runtime: DemoRuntime, tab: str, title: str, try_it: str, notice: str) -> None:
    with AK.box(title=title, on_mount=loose):
        with AK.column(spacing=6, on_mount=box_column):
            AK.paragraph(value=f"Try: {try_it}", on_mount=shrinkable)
            AK.paragraph(value=f"Notice: {notice}", style="caption", on_mount=shrinkable)
            with AK.row(on_mount=fill_row):
                AK.button(title=f"Explore {title}", on_click=partial(runtime.set_tab, tab))
                with mount(AK.mounts.views(stretch=1)):
                    AK.view()


@pyrolyze
def overview_panel(runtime: DemoRuntime) -> None:
    with AK.column(spacing=10, on_mount=fill_column):
        AK.paragraph(value="Explore reactive data flow with GRIP", style="headline", on_mount=shrinkable)
        AK.paragraph(
            value="See how values, actions, async providers, and streams fit into a context graph.",
            on_mount=shrinkable,
        )
        for pair_index, pair in keyed(enumerate(GUIDE_PAIRS), key=lambda item: item[0]):
            with AK.row(spacing=12, on_mount=top_row):
                for tab, title, try_it, notice in keyed(pair, key=lambda guide: guide[0]):
                    with mount(AK.mounts.views(stretch=1, hugging=1)):
                        guide_card(runtime, tab, title, try_it, notice)
        AK.paragraph(
            value="Use Show Graph to follow providers and values, View Code to read the current "
                  "example, or Dump Graph to save a snapshot.",
            on_mount=shrinkable,
        )


@pyrolyze
def example_guide(tab: str) -> None:
    for key, title, try_it, notice in keyed(GUIDES, key=lambda guide: guide[0]):
        if key == tab:
            with AK.box(title=title, on_mount=loose):
                with AK.column(spacing=4, on_mount=box_column):
                    AK.paragraph(value=f"Try: {try_it}", on_mount=shrinkable)
                    AK.paragraph(value=f"Notice: {notice}", style="caption",
                                 on_mount=shrinkable)


@pyrolyze
def clock_value(runtime: DemoRuntime) -> None:
    current_time = use_grip(runtime.grips.CURRENT_TIME, runtime.main_context)
    if isinstance(current_time, datetime):
        AK.paragraph(value=f"Time: {current_time:%H:%M:%S}", style="headline", on_mount=shrinkable)


@pyrolyze
def count_editor(runtime: DemoRuntime, count: int) -> None:
    editing, set_editing = use_state(False)

    def edit(draft: str) -> None:
        set_editing(True)
        runtime.edit_count(draft)

    def finish() -> None:
        runtime.finish_count_edit()
        set_editing(False)

    on_mount, on_unmount = finish_editing_handlers(finish)
    with AK.row(spacing=8, on_mount=fill_row):
        AK.button(title="-", on_click=runtime.decrement_count, min_width=44.0)
        # While a draft is open the field keeps what the user typed; the
        # committed count is written back when editing ends.
        with mount(AK.mounts.views(stretch=1, hugging=1)):
            AK.text(
                value=MISSING if editing else str(count), on_edit=edit,
                on_mount=on_mount, on_unmount=on_unmount, min_width=80.0,
            )
        AK.button(title="+", on_click=runtime.increment_count, min_width=44.0)


@pyrolyze
def description_editor(runtime: DemoRuntime) -> None:
    context = runtime.description_context
    description = use_grip(runtime.grips.DESCRIPTION, context)
    slug = use_grip(runtime.grips.DESCRIPTION_SLUG, context)
    stats = use_grip(runtime.grips.DESCRIPTION_STATS, context)
    editing, set_editing = use_state(False)

    def edit(draft: str) -> None:
        set_editing(True)
        runtime.edit_description(draft)

    def finish() -> None:
        runtime.finish_description_edit()
        set_editing(False)

    on_mount, on_unmount = finish_editing_handlers(finish)
    with AK.box(title="Text & derived values", on_mount=loose):
        with AK.column(spacing=6, on_mount=box_column):
            AK.paragraph(value="Description", on_mount=shrinkable)
            AK.text(
                value=MISSING if editing else (description or ""), on_edit=edit,
                on_mount=on_mount, on_unmount=on_unmount,
            )
            AK.paragraph(value=f"Stored value: {description or '—'}", on_mount=shrinkable)
            AK.paragraph(value=f"Computed slug: {slug or '—'}", on_mount=shrinkable)
            AK.paragraph(value=f"Text statistics: {stats or '—'}", on_mount=shrinkable)


@pyrolyze
def clock_panel(runtime: DemoRuntime) -> None:
    page_size = use_grip(runtime.grips.PAGE_SIZE, runtime.main_context)
    count_value = use_grip(runtime.grips.COUNT, runtime.main_context)
    count = int(count_value or 0)

    with AK.column(spacing=10, on_mount=fill_column):
        if count % 2 == 0:
            clock_value(runtime)
        else:
            AK.paragraph(value="Count is odd - no time", style="headline", on_mount=shrinkable)
        AK.paragraph(value=f"Page size: {_fmt(page_size)}", on_mount=shrinkable)
        count_editor(runtime, count)
        description_editor(runtime)


@pyrolyze
def calculator_panel(runtime: DemoRuntime) -> None:
    display_value = use_grip(runtime.grips.CALC_DISPLAY, runtime.main_context)
    display = display_value or "0"
    with AK.row(on_mount=fill_row):
        with AK.column(spacing=8, on_mount=fill_column, min_width=320.0, max_width=320.0):
            with AK.box(on_mount=loose):
                AK.paragraph(value=str(display), style="display", alignment="right", on_mount=shrinkable)
            for row_index, row in keyed(enumerate(_calculator_rows(runtime)), key=lambda item: item[0]):
                with AK.row(spacing=8, on_mount=fill_row):
                    for label, callback in keyed(row, key=lambda item: item[0]):
                        with mount(AK.mounts.views(stretch=1, hugging=1)):
                            AK.button(title=label, on_click=callback, min_height=32.0)
        with mount(AK.mounts.views(stretch=1)):
            AK.view()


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
    options = runtime.location_options

    with AK.box(title=title, on_mount=loose):
        with AK.column(spacing=6, on_mount=box_column):
            AK.paragraph(value=f"Location: {_fmt(geo_label or location)}",
                         on_mount=shrinkable)
            AK.popup(
                items=options, selected=location if location in options else None,
                on_select=partial(runtime.set_weather_location, column), on_mount=loose,
            )
            AK.paragraph(value=f"Temp (°C): {_fmt(temp)}", on_mount=shrinkable)
            AK.paragraph(value=f"Humidity (%): {_fmt(humidity)}", on_mount=shrinkable)
            AK.paragraph(value=f"Wind (kph): {_fmt(wind)}", on_mount=shrinkable)
            AK.paragraph(value=f"Wind Dir: {_fmt(wind_dir)}", on_mount=shrinkable)
            AK.paragraph(value=f"Rain chance (%): {_fmt(rain)}", on_mount=shrinkable)
            AK.paragraph(value=f"Sunny (%): {_fmt(sunny)}", on_mount=shrinkable)
            AK.paragraph(value=f"UV Index: {_fmt(uv)}", on_mount=shrinkable)


@pyrolyze
def weather_panel(runtime: DemoRuntime) -> None:
    provider_value = use_grip(runtime.grips.WEATHER_PROVIDER_NAME, runtime.main_context)
    provider = provider_value or "meteo"
    selected = WEATHER_PROVIDERS.index(provider) if provider in WEATHER_PROVIDERS else None

    with AK.column(spacing=10, on_mount=fill_column):
        with AK.row(spacing=12, on_mount=fill_row):
            AK.paragraph(value=f"Current weather provider: {provider}")
            AK.segmented(labels=WEATHER_PROVIDER_TITLES, selected=selected,
                         on_select=partial(_select_provider, runtime))
            with mount(AK.mounts.views(stretch=1)):
                AK.view()
        with AK.row(spacing=12, on_mount=top_row):
            with mount(AK.mounts.views(stretch=1, hugging=1)):
                weather_column(runtime, "A", "Location A")
            with mount(AK.mounts.views(stretch=1, hugging=1)):
                weather_column(runtime, "B", "Location B")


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
    with AK.box(title=f"Market {column}", on_mount=loose):
        with AK.column(spacing=6, on_mount=box_column):
            AK.paragraph(value="Source", style="caption", on_mount=shrinkable)
            AK.popup(
                items=tuple(COIN_SOURCE_LABELS.values()),
                selected=COIN_SOURCE_LABELS.get(source or "mock", "MockCoin"),
                on_select=partial(set_coin_source, source_tap), on_mount=loose,
            )
            AK.paragraph(value="Product", style="caption", on_mount=shrinkable)
            AK.popup(
                items=COIN_PRODUCTS, selected=product if product in COIN_PRODUCTS else None,
                on_select=partial(set_coin_product, product_tap), on_mount=loose,
            )
            AK.paragraph(value=f"Price (USD): {_coin_price(price)}", style="headline", on_mount=shrinkable)
            AK.paragraph(value=f"Volume: {f'{volume:,.2f}' if volume is not None else '-'}",
                         on_mount=shrinkable)
            AK.paragraph(value=f"Exchange: {_fmt(exchange)}", on_mount=shrinkable)
            AK.paragraph(value=f"Status: {_fmt(status)}", on_mount=shrinkable)
            AK.paragraph(
                value=f"Updated: {updated:%H:%M:%S}" if isinstance(updated, datetime) else "Updated: -",
                on_mount=shrinkable,
            )


@pyrolyze
def coin_panel() -> None:
    with AK.row(spacing=12, on_mount=top_row):
        with mount(AK.mounts.views(stretch=1, hugging=1)):
            push_coin_scope("A", coin_column)
        with mount(AK.mounts.views(stretch=1, hugging=1)):
            push_coin_scope("B", coin_column)


@pyrolyze
def example_page(runtime: DemoRuntime) -> None:
    current_tab_value = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    current_tab = current_tab_value or "overview"
    use_effect(runtime.release_unmounted_scopes, deps=(current_tab,))
    with AK.column(spacing=12, on_mount=fill_column):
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
        # Free height collects below the page, so panels stay at the top.
        with mount(AK.mounts.views(stretch=1)):
            AK.view()


@pyrolyze
def graph_inspector(services: InspectorServices) -> None:
    revision, set_revision = use_state(0)
    use_effect(lambda: _schedule_refresh(services.refresh_seconds, set_revision), deps=(services,))
    frame = services.refresh_for(revision)
    with AK.column(spacing=6, on_mount=box_column):
        with AK.row(spacing=8, on_mount=fill_row):
            AK.button(title="Refresh", on_click=partial(set_revision, lambda value: value + 1))
            with mount(AK.mounts.views(stretch=1, hugging=1)):
                AK.paragraph(value=graph_summary(frame), style="caption", on_mount=shrinkable)
        with mount(AK.mounts.views(stretch=1)):
            AK.code_view(value=graph_text(frame), editable=False, font_size=11.0, min_height=200.0)


@pyrolyze
def source_inspector(runtime: DemoRuntime) -> None:
    current_tab_value = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context)
    current_tab = current_tab_value if current_tab_value in TABS else "overview"
    AK.code_view(value=page_source(current_tab), editable=False, font_size=11.0, min_height=200.0)


@pyrolyze
def inspector_toolbar(services: InspectorServices, mode: str | None, set_mode) -> None:
    with AK.row(spacing=8, on_mount=fill_row):
        AK.button(
            title="Hide Graph" if mode == "graph" else "Show Graph",
            on_click=partial(set_mode, None if mode == "graph" else "graph"),
        )
        AK.button(
            title="Hide Code" if mode == "code" else "View Code",
            on_click=partial(set_mode, None if mode == "code" else "code"),
        )
        AK.button(title="Dump Graph", on_click=services.dump_graph)
        with mount(AK.mounts.views(stretch=1)):
            AK.view()


@pyrolyze
def grip_pyrolyze_appkit_demo_app(runtime: DemoRuntime, services: InspectorServices, size, minimum) -> None:
    mode, set_mode = use_state(None)
    with Window(
        WINDOW_TITLE, width=size[0], height=size[1], min_width=minimum[0], min_height=minimum[1],
    ):
        with AK.column(spacing=12, on_mount=window_column):
            app_header(runtime)
            tab_bar(runtime)
            with mount(AK.mounts.views(stretch=1)):
                example_page(runtime)
            inspector_toolbar(services, mode, set_mode)
        with mount(child_windows):
            if mode is not None:
                with Window(
                    "Live GRIP graph" if mode == "graph" else "Example source",
                    width=900, height=520, min_width=560, min_height=300, center=True,
                    on_close_requested=lambda: set_mode(None),
                ):
                    with AK.column(on_mount=window_column):
                        with mount(AK.mounts.views(stretch=1)):
                            if mode == "graph":
                                graph_inspector(services)
                            else:
                                source_inspector(runtime)
