"""GRIP controls and asynchronously loaded ticker histories."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from itertools import count

from grip_core import (
    AsyncRequestState,
    AsyncTap,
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

from .history import History, HistorySource, exponential_average


@dataclass(frozen=True)
class Series:
    symbol: str = ""
    color: int = 0
    transform: int = 0
    half_life: int = 30


@dataclass(frozen=True)
class SeriesRow:
    key: int
    context: GripContext


@dataclass(frozen=True)
class Curve:
    label: str
    color: int
    dates: tuple[float, ...]
    values: tuple[float, ...]


METRICS = ("Close", "Volume")
_COLORS = 5
_REGISTRY = GripRegistry()
ROWS: Grip[tuple[SeriesRow, ...]] = _REGISTRY.add("FinancialCharts.Rows", ())
SERIES = _REGISTRY.add("FinancialCharts.Series", Series())
METRIC: Grip[int] = _REGISTRY.add("FinancialCharts.Metric", 0)
METRIC_LABEL = _REGISTRY.add("FinancialCharts.MetricLabel", METRICS[0])
SYMBOL: Grip[str] = _REGISTRY.add("FinancialCharts.Symbol", "")
HISTORY = _REGISTRY.add("FinancialCharts.History", value_type=History)
HISTORY_STATE = _REGISTRY.add("FinancialCharts.HistoryState", value_type=AsyncRequestState)
CURVE = _REGISTRY.add("FinancialCharts.Curve", value_type=Curve)
HISTORY_STATUS = _REGISTRY.add("FinancialCharts.HistoryStatus", "")


def _history_tap(source: HistorySource, workers: ThreadPoolExecutor) -> AsyncTap:
    """Fetch one ticker per request and share results across chart rows."""
    async def fetch(params: AsyncTapParams) -> dict[Grip[History | None], History | None]:
        symbol = params.destination_params[SYMBOL]
        if not symbol:
            return {HISTORY: None}
        loop = asyncio.get_running_loop()
        return {HISTORY: await loop.run_in_executor(workers, source, symbol)}

    return create_async_tap(
        provides=(HISTORY,),
        destination_param_grips=(SYMBOL,),
        cache_ttl_ms=60_000,
        cleanup_delay_ms=0,
        state_grip=HISTORY_STATE,
        fetcher=fetch,
    )


def _history_status(symbol: str, history: History | None, request: AsyncRequestState | None) -> str:
    if not symbol:
        return "Enter a ticker to load a series."
    if request is not None and request.state.error is not None:
        return f"Could not load {symbol}: {request.state.error}"
    if history is None:
        return f"Loading {symbol}…"
    if not history.dates:
        return f"No data for {symbol}"
    return f"{symbol} · {len(history.dates)} daily bars"


def _curve_for(series: Series, history: History | None, metric: int) -> Curve | None:
    if history is None or not history.dates:
        return None

    values = history.close if metric == 0 else history.volume
    label = series.symbol
    if series.transform == 1:
        values = exponential_average(values, series.half_life)
        label = f"{label} EMA ({series.half_life})"
    return Curve(label, series.color, history.dates, values)


def _series_outputs(params: FunctionTapComputeArgs) -> dict[Grip, object]:
    series = params.get_destination_param(SERIES)
    history = params.get_destination_param(HISTORY)
    request = params.get_destination_param(HISTORY_STATE)
    metric = params.get_home_param(METRIC)
    return {
        CURVE: _curve_for(series, history, metric),
        HISTORY_STATUS: _history_status(series.symbol, history, request),
    }


class ChartRuntime:
    """Own the chart's graph and the actions used by the view."""

    def __init__(self, source: HistorySource) -> None:
        self.grok = Grok(_REGISTRY)
        self.context = self.grok.main_presentation_context
        self._next_key = count(2)
        self._settings: dict[int, AtomValueTap] = {}
        self._rows = create_atom_value_tap(ROWS, initial=(self._make_row(1, Series("AAPL")),))
        self._metric = create_atom_value_tap(METRIC)
        self._history_workers = ThreadPoolExecutor(max_workers=3)

        home = self.grok.main_home_context
        home.register_tap(self._rows)
        home.register_tap(self._metric)
        home.register_tap(_history_tap(source, self._history_workers))
        home.register_tap(create_function_tap(
            provides=(METRIC_LABEL,),
            home_param_grips=(METRIC,),
            compute=lambda params: {METRIC_LABEL: METRICS[params.get_home_param(METRIC)]},
        ))
        home.register_tap(create_function_tap(
            provides=(CURVE, HISTORY_STATUS),
            destination_param_grips=(SERIES, HISTORY, HISTORY_STATE),
            home_param_grips=(METRIC,),
            compute=_series_outputs,
        ))

    def _make_row(self, key: int, series: Series) -> SeriesRow:
        # A fresh scope for a different ticker cannot see the old ticker's result.
        context = self.context.create_child()
        settings = create_atom_value_tap(SERIES, initial=series)
        context.register_tap(settings)
        context.register_tap(create_atom_value_tap(SYMBOL, initial=series.symbol))
        self._settings[key] = settings
        return SeriesRow(key, context)

    def add_series(self) -> None:
        key = next(self._next_key)
        row = self._make_row(key, Series(color=(key - 1) % _COLORS))
        self._rows.update(lambda current: (*current, row))

    def remove_series(self, key: int) -> None:
        self._settings.pop(key, None)
        self._rows.update(lambda current: tuple(row for row in current if row.key != key))

    def update_series(self, key: int, **updates: object) -> None:
        settings = self._settings.get(key)
        if settings is None:
            return
        current = settings.get()
        updated = replace(current, **updates)
        if current.symbol == updated.symbol:
            settings.set(updated)
        else:
            row = self._make_row(key, updated)
            self._rows.update(lambda rows: tuple(row if item.key == key else item for item in rows))

    def set_metric(self, index: int) -> None:
        self._metric.set(index)

    def close(self) -> None:
        try:
            self.grok.close()
        finally:
            self._history_workers.shutdown(wait=False, cancel_futures=True)
