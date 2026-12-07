"""Interchangeable history sources and a chart transform."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from random import Random


@dataclass(frozen=True)
class History:
    dates: tuple[float, ...]
    close: tuple[float, ...]
    volume: tuple[float, ...]


type HistorySource = Callable[[str], History]


def sample_history(symbol: str) -> History:
    """Generate repeatable daily bars for any ticker."""
    random = Random(symbol)
    start = datetime(2025, 1, 1, tzinfo=UTC)
    dates: list[float] = []
    close: list[float] = []
    volume: list[float] = []
    price = random.uniform(70, 130)
    for offset in range(365):
        day = start + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        price *= 1 + random.gauss(0.0006, 0.014)
        dates.append(day.timestamp())
        close.append(price)
        volume.append(random.uniform(1_000_000, 15_000_000))
    return History(tuple(dates), tuple(close), tuple(volume))


def yahoo_history(symbol: str) -> History:
    """Fetch a year of daily bars from Yahoo Finance."""
    import yfinance

    frame = yfinance.Ticker(symbol).history(
        period="1y", auto_adjust=False, actions=False, timeout=8, raise_errors=True,
    )
    if frame.empty:
        return History((), (), ())

    dates: list[float] = []
    close: list[float] = []
    volume: list[float] = []
    for stamp, raw_close, raw_volume in zip(
        frame.index, frame["Close"], frame["Volume"], strict=True,
    ):
        closing_price = float(raw_close)
        traded_volume = float(raw_volume)
        if isfinite(closing_price) and isfinite(traded_volume):
            dates.append(stamp.timestamp())
            close.append(closing_price)
            volume.append(traded_volume)
    return History(tuple(dates), tuple(close), tuple(volume))


def exponential_average(values: tuple[float, ...], half_life: int) -> tuple[float, ...]:
    """Return a normalized exponential average with the given half-life in bars."""
    decay = 0.5 ** (1 / half_life)
    total = weight = 0.0
    averaged: list[float] = []
    for value in values:
        total = value + decay * total
        weight = 1 + decay * weight
        averaged.append(total / weight)
    return tuple(averaged)
