"""Runtime orchestration and test-friendly interface for grip-py-demo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any, cast

from grip_core import (
    Drip,
    GripContext,
    Grok,
    QueryBinding,
    TapMatcher,
    create_atom_value_tap,
    with_one_of,
)

from grip_py_demo.shared.constants import LOCATION_OPTIONS
from grip_py_demo.shared.openmeteo_taps import LocationToGeoTap, OpenMeteoWeatherTap
from grip_py_demo.shared.taps import CalculatorTap, ClockTap, FormulaWeatherTap
from grip_pyrolyze import BufferedTextInput, GRIP_DEFAULT_REGISTRY, use_grip_child_context

from .coin_scopes import CoinScopes
from .description import configure_description
from .grips import DemoGrips, ProviderName, TabName, WeatherGrips
from .guides import TABS
from .panel_host import PANELS_AVAILABLE


@dataclass(frozen=True, slots=True)
class WeatherSnapshot:
    provider: ProviderName
    location_label: str
    temp_c: float | None
    humidity_pct: int | None
    wind_speed_kph: int | None
    wind_dir: str
    rain_pct: int | None
    sunny_pct: int | None
    uv_index: float | None


class DemoRuntime:
    """High-level API around the grip-core-py runtime used by tests and UI."""

    location_options = LOCATION_OPTIONS

    def __init__(self, *, initial_time: datetime | None = None) -> None:
        self.registry = GRIP_DEFAULT_REGISTRY
        self.grips = DemoGrips
        self.weather_grips = WeatherGrips
        self.grok = Grok(self.registry)
        self._drips: dict[tuple[str, str], Drip[Any]] = {}

        self.main_context = self.grok.main_presentation_context

        self.clock_tap = ClockTap(self.grips, initial_time=initial_time)
        self._wall_clock = initial_time is None
        self.count_tap = create_atom_value_tap(self.grips.COUNT, initial=1)
        self.tab_tap = create_atom_value_tap(self.grips.CURRENT_TAB, initial="overview")
        self.page_size_tap = create_atom_value_tap(self.grips.PAGE_SIZE, initial=50)
        self.description_context = use_grip_child_context("description", ctx=self.main_context)
        self.description_tap = configure_description(self.description_context)
        self.count_input = BufferedTextInput("", hold_draft=True)
        self.description_input = BufferedTextInput("", hold_draft=True)
        self.coins: CoinScopes | None = None
        self._coin_visit = 0
        self._closed = False
        self.weather_provider_tap = create_atom_value_tap(
            self.grips.WEATHER_PROVIDER_NAME,
            initial="meteo",
        )
        self.calculator_tap = CalculatorTap(self.grips)
        self.location_to_geo_tap = LocationToGeoTap(self.weather_grips)

        home = self.grok.main_home_context
        home.register_tap(self.clock_tap)
        home.register_tap(self.count_tap)
        home.register_tap(self.tab_tap)
        if PANELS_AVAILABLE:
            from .panel_theme import OCEAN, PANEL_THEME

            self.panel_theme_tap = create_atom_value_tap(PANEL_THEME, initial=OCEAN)
            home.register_tap(self.panel_theme_tap)
        home.register_tap(self.page_size_tap)
        home.register_tap(self.weather_provider_tap)
        home.register_tap(self.calculator_tap)
        home.register_tap(self.location_to_geo_tap)

        self.meteo_weather_tap = OpenMeteoWeatherTap(self.weather_grips)
        self.mock_weather_tap = FormulaWeatherTap(self.weather_grips, provider="mock")

        self._matcher = TapMatcher(self.grok.main_home_context, self.main_context)
        self._matcher.add_binding(
            QueryBinding(
                id="meteo-weather",
                query=with_one_of(self.grips.WEATHER_PROVIDER_NAME, "meteo").build(),
                tap=self.meteo_weather_tap,
                base_score=5,
            )
        )
        self._matcher.add_binding(
            QueryBinding(
                id="mock-weather",
                query=with_one_of(self.grips.WEATHER_PROVIDER_NAME, "mock").build(),
                tap=self.mock_weather_tap,
                base_score=5,
            )
        )

        self.header_context = use_grip_child_context("header", ctx=self.main_context)
        self.header_location_tap = create_atom_value_tap(
            self.weather_grips.WEATHER_LOCATION,
            initial="Sydney",
        )
        self.header_context.register_tap(self.header_location_tap)

        self.column_contexts: dict[str, GripContext] = {
            "A": use_grip_child_context("weather:A", ctx=self.main_context),
            "B": use_grip_child_context("weather:B", ctx=self.main_context),
        }
        self.location_taps = {
            "A": create_atom_value_tap(self.weather_grips.WEATHER_LOCATION, initial="Sydney"),
            "B": create_atom_value_tap(self.weather_grips.WEATHER_LOCATION, initial="Melbourne"),
        }
        self.column_contexts["A"].register_tap(self.location_taps["A"])
        self.column_contexts["B"].register_tap(self.location_taps["B"])

    def _read(self, grip: Any, *, ctx: GripContext | None = None) -> Any:
        return self.get_or_create_drip(grip, ctx=ctx).get()

    def get_or_create_drip(self, grip: Any, *, ctx: GripContext | None = None) -> Drip[Any]:
        context = ctx or self.main_context
        key = (context.id, grip.key)
        existing = self._drips.get(key)
        if existing is not None:
            return existing
        created = self.grok.query(grip, context)
        self._drips[key] = created
        return created

    def get_time(self) -> datetime:
        value = self._read(self.grips.CURRENT_TIME)
        return value if isinstance(value, datetime) else datetime.now().replace(microsecond=0)

    def get_page_size(self) -> int:
        return int(self._read(self.grips.PAGE_SIZE) or 0)

    def get_description(self) -> str:
        return str(self._read(self.grips.DESCRIPTION, ctx=self.description_context) or "")

    def get_count(self) -> int:
        return int(self._read(self.grips.COUNT) or 0)

    @property
    def count_editing(self) -> bool:
        return self.count_input.is_editing

    @property
    def description_editing(self) -> bool:
        return self.description_input.is_editing

    def edit_count(self, draft: str) -> None:
        self.count_input.record_edit(draft)
        if not re.fullmatch(r"-?[0-9]+", draft):
            return
        digits = draft.lstrip("-").lstrip("0") or "0"
        if len(digits) > 16:
            return
        value = int(digits) * (-1 if draft.startswith("-") else 1)
        if abs(value) <= 2**53 - 1:
            self.count_tap.set(value)

    def finish_count_edit(self) -> str:
        return self.count_input.finish_edit(str(self.get_count()))

    def edit_description(self, draft: str) -> None:
        self.description_input.record_edit(draft)
        self.description_tap.set(draft.upper())

    def finish_description_edit(self) -> str:
        return self.description_input.finish_edit(self.get_description())

    def increment_count(self) -> None:
        self.count_tap.update(lambda count: int(count or 0) + 1)

    def decrement_count(self) -> None:
        self.count_tap.update(lambda count: int(count or 0) - 1)

    def is_clock_visible(self) -> bool:
        return self.get_count() % 2 == 0

    def get_tab(self) -> TabName:
        tab = self._read(self.grips.CURRENT_TAB)
        if tab in TABS:
            return cast(TabName, tab)
        return "overview"

    def set_tab(self, tab: TabName) -> None:
        if self._closed:
            return
        if tab not in TABS:
            raise ValueError(f"unsupported tab: {tab}")
        if tab == "coins" and self.coins is None:
            self._coin_visit += 1
            self.coins = CoinScopes(self.main_context, self._coin_visit)
        if tab != "clock":
            if self.count_editing:
                self.finish_count_edit()
            if self.description_editing:
                self.finish_description_edit()
        self.tab_tap.set(tab)

    def release_unmounted_scopes(self) -> None:
        # Only detach providers after committing the render that removes the viewers.
        if self.get_tab() != "coins":
            self._close_coin_scopes()

    def _close_coin_scopes(self) -> None:
        scopes, self.coins = self.coins, None
        if scopes is not None:
            scopes.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._close_coin_scopes()
        finally:
            self.grok.close()

    def get_calc_display(self) -> str:
        return str(self._read(self.grips.CALC_DISPLAY) or "0")

    def _invoke_calc(self, grip: Any, *args: Any) -> None:
        fn = self._read(grip)
        if callable(fn):
            fn(*args)

    def press_digit(self, digit: int) -> None:
        self._invoke_calc(self.grips.CALC_DIGIT_PRESSED, digit)

    def press_operator(self, op: str) -> None:
        mapping = {
            "+": self.grips.CALC_ADD_PRESSED,
            "-": self.grips.CALC_SUB_PRESSED,
            "*": self.grips.CALC_MUL_PRESSED,
            "/": self.grips.CALC_DIV_PRESSED,
        }
        grip = mapping.get(op)
        if grip is None:
            raise ValueError(f"unsupported operator: {op}")
        self._invoke_calc(grip)

    def press_equals(self) -> None:
        self._invoke_calc(self.grips.CALC_EQUALS_PRESSED)

    def press_clear(self) -> None:
        self._invoke_calc(self.grips.CALC_CLEAR_PRESSED)

    def get_weather_provider(self) -> ProviderName:
        provider = str(self._read(self.grips.WEATHER_PROVIDER_NAME) or "meteo")
        return provider if provider in {"meteo", "mock"} else "meteo"

    def set_weather_provider(self, provider: ProviderName) -> None:
        if provider not in {"meteo", "mock"}:
            raise ValueError(f"unsupported provider: {provider}")
        self.weather_provider_tap.set(provider)

    def _column_context(self, column: str) -> GripContext:
        key = column.upper()
        if key not in self.column_contexts:
            raise ValueError(f"unsupported column: {column}")
        return self.column_contexts[key]

    def get_weather_location(self, column: str) -> str:
        context = self._column_context(column)
        return str(self._read(self.weather_grips.WEATHER_LOCATION, ctx=context) or "")

    def set_weather_location(self, column: str, location: str) -> None:
        key = column.upper()
        if key not in self.location_taps:
            raise ValueError(f"unsupported column: {column}")
        self.location_taps[key].set(location)

    def get_header_temp(self) -> float | None:
        temp = self._read(self.weather_grips.WEATHER_TEMP_C, ctx=self.header_context)
        return float(temp) if temp is not None else None

    def get_weather_snapshot(self, column: str) -> WeatherSnapshot:
        context = self._column_context(column)
        provider = self.get_weather_provider()
        return WeatherSnapshot(
            provider=provider,
            location_label=str(self._read(self.weather_grips.GEO_LABEL, ctx=context) or ""),
            temp_c=_to_float(self._read(self.weather_grips.WEATHER_TEMP_C, ctx=context)),
            humidity_pct=_to_int(self._read(self.weather_grips.WEATHER_HUMIDITY, ctx=context)),
            wind_speed_kph=_to_int(self._read(self.weather_grips.WEATHER_WIND_SPEED, ctx=context)),
            wind_dir=str(self._read(self.weather_grips.WEATHER_WIND_DIR, ctx=context) or ""),
            rain_pct=_to_int(self._read(self.weather_grips.WEATHER_RAIN_PCT, ctx=context)),
            sunny_pct=_to_int(self._read(self.weather_grips.WEATHER_SUNNY_PCT, ctx=context)),
            uv_index=_to_float(self._read(self.weather_grips.WEATHER_UV_INDEX, ctx=context)),
        )

    def tick_clock(self, seconds: int = 1) -> None:
        self.clock_tap.tick(seconds)

    def tick_weather(self, step: int = 1) -> None:
        # Poll asynchronous meteo taps and advance deterministic mock weather.
        self.location_to_geo_tap.produce()
        self.meteo_weather_tap.produce()
        self.mock_weather_tap.tick(step)

    def tick(self) -> None:
        if self._closed:
            return
        if self.get_tab() == "clock" and self.is_clock_visible():
            if self._wall_clock:
                self.clock_tap.set_time(datetime.now())
            else:
                self.tick_clock(1)
        self.tick_weather(1)


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)
