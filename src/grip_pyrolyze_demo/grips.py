"""Grip catalog definitions for the PySide6 demo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from grip_core import AtomValueTap, Grip
from grip_py_demo.shared.cointaps import CoinSource
from grip_py_demo.shared.taps import ProviderName
from grip_pyrolyze import define_grip

ExampleTab = Literal["clock", "calc", "weather", "coins", "panels"]
TabName = Literal["overview", "clock", "calc", "weather", "coins", "panels"]


class DemoGrips:
    """Core demo grips defined once as class-level constants."""

    CURRENT_TIME: Grip[datetime] = define_grip(
        "CurrentTime",
        datetime.now().replace(microsecond=0),
    )
    PAGE_SIZE: Grip[int] = define_grip("PageSize", 50)
    DESCRIPTION: Grip[str] = define_grip("Description", "")
    DESCRIPTION_SLUG: Grip[str] = define_grip("DescriptionSlug", "")
    DESCRIPTION_STATS: Grip[str] = define_grip("DescriptionStats", "")
    COUNT: Grip[int] = define_grip("Count", 1)
    CALC_DISPLAY: Grip[str] = define_grip("CalcDisplay", "0")
    CURRENT_TAB: Grip[TabName] = define_grip("CurrentTab", "overview")
    WEATHER_PROVIDER_NAME: Grip[ProviderName] = define_grip(
        "WeatherProvider",
        "meteo",
    )
    CALC_DIGIT_PRESSED: Grip[Callable[[int], None] | None] = define_grip(
        "Calc.DigitPressed",
        value_type=object,
    )
    CALC_ADD_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.AddPressed",
        value_type=object,
    )
    CALC_SUB_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.SubPressed",
        value_type=object,
    )
    CALC_MUL_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.MulPressed",
        value_type=object,
    )
    CALC_DIV_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.DivPressed",
        value_type=object,
    )
    CALC_EQUALS_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.EqualsPressed",
        value_type=object,
    )
    CALC_CLEAR_PRESSED: Grip[Callable[[], None] | None] = define_grip(
        "Calc.ClearPressed",
        value_type=object,
    )


class WeatherGrips:
    """Weather grips defined once as class-level constants."""

    WEATHER_TEMP_C: Grip[float | None] = define_grip(
        "Weather.TempC",
        value_type=float,
    )
    WEATHER_HUMIDITY: Grip[int | None] = define_grip(
        "Weather.HumidityPct",
        value_type=int,
    )
    WEATHER_WIND_SPEED: Grip[int | None] = define_grip(
        "Weather.WindSpeedKph",
        value_type=int,
    )
    WEATHER_WIND_DIR: Grip[str] = define_grip("Weather.WindDir", "")
    WEATHER_RAIN_PCT: Grip[int | None] = define_grip(
        "Weather.RainPct",
        value_type=int,
    )
    WEATHER_SUNNY_PCT: Grip[int | None] = define_grip(
        "Weather.SunnyPct",
        value_type=int,
    )
    WEATHER_UV_INDEX: Grip[float | None] = define_grip(
        "Weather.UV",
        value_type=float,
    )
    WEATHER_LOCATION: Grip[str | None] = define_grip(
        "Weather.Location",
        value_type=str,
    )
    GEO_LAT: Grip[float | None] = define_grip(
        "Geo.Lat",
        value_type=float,
    )
    GEO_LNG: Grip[float | None] = define_grip(
        "Geo.Lng",
        value_type=float,
    )
    GEO_LABEL: Grip[str] = define_grip("Geo.Label", "")


@dataclass(frozen=True, eq=False)
class CoinAtomHandle:
    """Expose an atom's setter without exposing its graph to the inspector's repr."""

    _tap: AtomValueTap = field(repr=False)

    def set(self, value: str) -> None:
        self._tap.set(value)


class CoinGrips:
    """Coin stream grips defined once as class-level constants."""

    COIN_SOURCE: Grip[CoinSource] = define_grip("Coin.Source", "mock")
    COIN_PRODUCT: Grip[str] = define_grip("Coin.Product", "BTC-USD")
    COIN_SOURCE_TAP: Grip[CoinAtomHandle | None] = define_grip(
        "Coin.SourceTap", value_type=CoinAtomHandle,
    )
    COIN_PRODUCT_TAP: Grip[CoinAtomHandle | None] = define_grip(
        "Coin.ProductTap", value_type=CoinAtomHandle,
    )
    COIN_PRICE_USD: Grip[float | None] = define_grip(
        "Coin.PriceUsd",
        value_type=float,
    )
    COIN_VOLUME: Grip[float | None] = define_grip(
        "Coin.Volume",
        value_type=float,
    )
    COIN_EXCHANGE: Grip[str] = define_grip("Coin.Exchange", "")
    COIN_STATUS: Grip[str] = define_grip("Coin.Status", "idle")
    COIN_UPDATED_AT: Grip[datetime | None] = define_grip(
        "Coin.UpdatedAt",
        value_type=datetime,
    )
