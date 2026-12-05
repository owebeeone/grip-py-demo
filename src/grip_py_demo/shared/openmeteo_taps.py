"""Open-Meteo geocoding and weather taps shared by both demo apps."""

from __future__ import annotations

import asyncio
import queue
import threading
import time
from collections.abc import Callable, Coroutine
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx
from grip_core import BaseTap, GripContext

# The app's `WeatherGrips` catalog class.
WeatherCatalog = Any


async def fetch_geocode_json_async(location: str, *, timeout_s: float = 5.0) -> dict[str, Any]:
    """Fetch geocoding payload from Open-Meteo."""
    url = (
        "https://geocoding-api.open-meteo.com/v1/search"
        f"?name={quote(location)}&count=1&language=en&format=json"
    )
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()


async def fetch_weather_json_async(lat: float, lng: float, *, timeout_s: float = 7.0) -> dict[str, Any]:
    """Fetch weather payload from Open-Meteo."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lng}"
        "&current_weather=true"
        "&hourly=relativehumidity_2m,precipitation_probability,cloudcover,uv_index"
    )
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()


def parse_geocode_payload(
    payload: dict[str, Any],
    *,
    fallback_label: str,
) -> tuple[float | None, float | None, str]:
    """Map Open-Meteo geocode response into grip values."""
    results = payload.get("results") or []
    if not results:
        return None, None, fallback_label

    first = results[0] or {}
    lat = first.get("latitude")
    lng = first.get("longitude")
    label = str(first.get("name") or fallback_label)

    return _to_float(lat), _to_float(lng), label


def parse_weather_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Map Open-Meteo weather response into weather grip fields."""
    current = payload.get("current_weather") or {}
    hourly = payload.get("hourly") or {}

    times = list(hourly.get("time") or [])
    current_iso = str(current.get("time") or "")
    hour_ix = nearest_hour_index(times, current_iso)

    humidity_values = list(hourly.get("relativehumidity_2m") or [])
    rain_values = list(hourly.get("precipitation_probability") or [])
    cloud_values = list(hourly.get("cloudcover") or [])
    uv_values = list(hourly.get("uv_index") or [])

    humidity = _value_at(humidity_values, hour_ix)
    rain = _value_at(rain_values, hour_ix)
    cloud = _value_at(cloud_values, hour_ix)
    uv = _value_at(uv_values, hour_ix)

    rain_pct = _to_int(rain)
    sunny_pct = None if cloud is None else max(0, 100 - _to_int(cloud))

    return {
        "temp_c": _to_float(current.get("temperature")),
        "humidity_pct": _to_int(humidity),
        "wind_speed_kph": _to_float(current.get("windspeed")),
        "wind_dir": to_compass(_to_float(current.get("winddirection"))),
        "rain_pct": rain_pct,
        "sunny_pct": sunny_pct,
        "uv_index": _to_float(uv),
    }


def to_compass(degrees: float | None) -> str:
    """Convert wind direction degrees to 16-point compass text."""
    if degrees is None:
        return ""
    directions = (
        "N",
        "NNE",
        "NE",
        "ENE",
        "E",
        "ESE",
        "SE",
        "SSE",
        "S",
        "SSW",
        "SW",
        "WSW",
        "W",
        "WNW",
        "NW",
        "NNW",
    )
    index = int(round((degrees % 360) / 22.5)) % 16
    return directions[index]


def nearest_hour_index(hourly_times: list[str], current_iso: str) -> int:
    """Pick nearest hourly index for the provided current timestamp."""
    if not hourly_times:
        return 0

    try:
        exact_ix = hourly_times.index(current_iso)
        return exact_ix
    except ValueError:
        pass

    try:
        current_key = _iso_to_epoch_minutes(current_iso)
    except ValueError:
        return 0

    best_ix = 0
    best_delta = 10**18
    for index, iso in enumerate(hourly_times):
        try:
            value = _iso_to_epoch_minutes(iso)
        except ValueError:
            continue
        delta = abs(value - current_key)
        if delta < best_delta:
            best_delta = delta
            best_ix = index
    return best_ix


def _iso_to_epoch_minutes(value: str) -> int:
    from datetime import datetime

    dt = datetime.fromisoformat(value)
    return int(dt.timestamp() // 60)


def _value_at(values: list[Any], index: int) -> Any:
    if index < 0 or index >= len(values):
        return None
    return values[index]


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int:
    if value is None:
        return 0
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return 0


@dataclass(slots=True)
class _CacheEntry:
    value: dict[str, Any]
    expires_at: float


class _AsyncWorker:
    """Single background asyncio loop for non-blocking network fetches."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="grip-py-demo-asyncio",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        self._loop.run_forever()

    def submit(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop)


_ASYNC_WORKER: _AsyncWorker | None = None
_ASYNC_WORKER_LOCK = threading.Lock()


def _async_worker() -> _AsyncWorker:
    """Start the shared fetch loop on first use rather than at import."""
    global _ASYNC_WORKER
    with _ASYNC_WORKER_LOCK:
        if _ASYNC_WORKER is None:
            _ASYNC_WORKER = _AsyncWorker()
        return _ASYNC_WORKER


FAILED_FETCH_RETRY_S = 5.0
"""Seconds to wait before fetching again after a failed fetch."""


class _CachingFetchTap(BaseTap):
    """Publish per-destination values from background fetches cached by request key.

    Only successful fetches are cached. A failed fetch is retried after
    `FAILED_FETCH_RETRY_S` while the last good value, if any, stays
    published; a fetch cancelled on detach is dropped.
    """

    def __init__(self, *, provides: tuple[Any, ...], destination_param_grips: tuple[Any, ...], cache_ttl_s: float):
        super().__init__(provides=provides, destination_param_grips=destination_param_grips)
        self._cache_ttl_s = cache_ttl_s
        self._failure_retry_s = FAILED_FETCH_RETRY_S
        self._cache: dict[str, _CacheEntry] = {}
        self._failed_until: dict[str, float] = {}
        self._worker = _async_worker()
        self._inflight: dict[str, Future[dict[str, Any]]] = {}
        self._completed: queue.SimpleQueue[tuple[str, Future[dict[str, Any]]]] = queue.SimpleQueue()

    def on_detach(self) -> None:
        for future in tuple(self._inflight.values()):
            future.cancel()
        self._inflight.clear()
        super().on_detach()

    def produce(self, *, dest_context: GripContext | None = None) -> None:
        self._drain_completed_fetches()
        if dest_context is not None:
            self.publish(self._updates_for(dest_context), dest_context=dest_context)
            return

        if self._producer is None:
            return
        for node in tuple(self._producer.get_destinations().keys()):
            ctx = node.get_context()
            if ctx is None:
                continue
            self.publish(self._updates_for(ctx), dest_context=ctx)

    def _updates_for(self, context: GripContext) -> dict[Any, Any]:
        raise NotImplementedError

    def _lookup(self, key: str, fetch: Callable[[], Coroutine[Any, Any, dict[str, Any]]]) -> dict[str, Any] | None:
        """Return the cached value for `key`, fetching it again when it is missing or expired."""
        now = time.time()
        cached = self._cache.get(key)
        if cached is not None and cached.expires_at > now:
            return cached.value
        if key not in self._inflight and self._failed_until.get(key, 0.0) <= now:
            self._start_fetch(key, fetch())
        return cached.value if cached is not None else None

    def _start_fetch(self, key: str, coroutine: Coroutine[Any, Any, dict[str, Any]]) -> None:
        future = self._worker.submit(coroutine)
        self._inflight[key] = future
        future.add_done_callback(lambda done: self._completed.put((key, done)))

    def _drain_completed_fetches(self) -> None:
        now = time.time()
        while True:
            try:
                key, future = self._completed.get_nowait()
            except queue.Empty:
                break
            if self._inflight.get(key) is future:
                del self._inflight[key]
            if future.cancelled():
                continue
            if future.exception() is not None:
                self._failed_until[key] = now + self._failure_retry_s
                continue
            self._failed_until.pop(key, None)
            self._cache[key] = _CacheEntry(value=future.result(), expires_at=now + self._cache_ttl_s)


class LocationToGeoTap(_CachingFetchTap):
    """Resolve `Weather.Location` into geo coordinates + display label."""

    def __init__(self, weather_grips: WeatherCatalog, *, cache_ttl_s: int = 30 * 60):
        super().__init__(
            provides=(
                weather_grips.GEO_LAT,
                weather_grips.GEO_LNG,
                weather_grips.GEO_LABEL,
            ),
            destination_param_grips=(weather_grips.WEATHER_LOCATION,),
            cache_ttl_s=cache_ttl_s,
        )
        self._grips = weather_grips

    def _updates_for(self, context: GripContext) -> dict[Any, Any]:
        location = str(
            self.get_destination_param_value(context, self._grips.WEATHER_LOCATION) or ""
        ).strip()
        if not location:
            return {
                self._grips.GEO_LAT: None,
                self._grips.GEO_LNG: None,
                self._grips.GEO_LABEL: "",
            }

        data = self._lookup(location.lower(), lambda: self._fetch_and_parse_geocode(location))
        if data is None:
            data = {"lat": None, "lng": None, "label": location}
        return {
            self._grips.GEO_LAT: data["lat"],
            self._grips.GEO_LNG: data["lng"],
            self._grips.GEO_LABEL: data["label"],
        }

    async def _fetch_and_parse_geocode(self, location: str) -> dict[str, Any]:
        payload = await fetch_geocode_json_async(location)
        lat, lng, label = parse_geocode_payload(payload, fallback_label=location)
        return {"lat": lat, "lng": lng, "label": label}


class OpenMeteoWeatherTap(_CachingFetchTap):
    """Fetch live weather using destination geo coordinates."""

    def __init__(self, weather_grips: WeatherCatalog, *, cache_ttl_s: int = 10 * 60):
        super().__init__(
            provides=(
                weather_grips.WEATHER_TEMP_C,
                weather_grips.WEATHER_HUMIDITY,
                weather_grips.WEATHER_WIND_SPEED,
                weather_grips.WEATHER_WIND_DIR,
                weather_grips.WEATHER_RAIN_PCT,
                weather_grips.WEATHER_SUNNY_PCT,
                weather_grips.WEATHER_UV_INDEX,
            ),
            destination_param_grips=(weather_grips.GEO_LAT, weather_grips.GEO_LNG),
            cache_ttl_s=cache_ttl_s,
        )
        self._grips = weather_grips

    def _updates_for(self, context: GripContext) -> dict[Any, Any]:
        lat = _to_float(self.get_destination_param_value(context, self._grips.GEO_LAT))
        lng = _to_float(self.get_destination_param_value(context, self._grips.GEO_LNG))
        if lat is None or lng is None:
            return _weather_defaults(self._grips)

        mapped = self._lookup(f"{lat:.4f}:{lng:.4f}", lambda: self._fetch_and_parse_weather(lat, lng))
        if mapped is None:
            mapped = _weather_payload_defaults()
        return {
            self._grips.WEATHER_TEMP_C: mapped.get("temp_c"),
            self._grips.WEATHER_HUMIDITY: mapped.get("humidity_pct"),
            self._grips.WEATHER_WIND_SPEED: mapped.get("wind_speed_kph"),
            self._grips.WEATHER_WIND_DIR: str(mapped.get("wind_dir") or ""),
            self._grips.WEATHER_RAIN_PCT: mapped.get("rain_pct"),
            self._grips.WEATHER_SUNNY_PCT: mapped.get("sunny_pct"),
            self._grips.WEATHER_UV_INDEX: mapped.get("uv_index"),
        }

    async def _fetch_and_parse_weather(self, lat: float, lng: float) -> dict[str, Any]:
        payload = await fetch_weather_json_async(lat, lng)
        return parse_weather_payload(payload)



def _weather_defaults(grips: WeatherCatalog) -> dict[Any, Any]:
    mapped = _weather_payload_defaults()
    return {
        grips.WEATHER_TEMP_C: mapped["temp_c"],
        grips.WEATHER_HUMIDITY: mapped["humidity_pct"],
        grips.WEATHER_WIND_SPEED: mapped["wind_speed_kph"],
        grips.WEATHER_WIND_DIR: mapped["wind_dir"],
        grips.WEATHER_RAIN_PCT: mapped["rain_pct"],
        grips.WEATHER_SUNNY_PCT: mapped["sunny_pct"],
        grips.WEATHER_UV_INDEX: mapped["uv_index"],
    }


def _weather_payload_defaults() -> dict[str, Any]:
    return {
        "temp_c": None,
        "humidity_pct": None,
        "wind_speed_kph": None,
        "wind_dir": "",
        "rain_pct": None,
        "sunny_pct": None,
        "uv_index": None,
    }
