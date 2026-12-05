from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from grip_py_demo.demo_runtime import DemoRuntime
from grip_py_demo.grips import WeatherGrips
from grip_py_demo.shared import openmeteo_taps
from grip_py_demo.shared.openmeteo_taps import (
    LocationToGeoTap,
    OpenMeteoWeatherTap,
    parse_geocode_payload,
    parse_weather_payload,
)


def _tick_until(runtime: DemoRuntime, predicate, timeout_s: float = 2.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        # Reading subscribes the header and both columns, as the UI does.
        runtime.get_header_temp()
        runtime.get_weather_snapshot("A")
        runtime.get_weather_snapshot("B")
        runtime.tick_weather()
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition not satisfied before timeout")


@pytest.fixture
def offline_then_online(monkeypatch: pytest.MonkeyPatch):
    """Make one fetch function fail until `state["online"]` is set."""
    monkeypatch.setattr(openmeteo_taps, "FAILED_FETCH_RETRY_S", 0.0, raising=False)
    state = {"online": False, "calls": 0}

    def install(name: str) -> dict:
        working = getattr(openmeteo_taps, name)

        async def flaky(*args, **kwargs):
            state["calls"] += 1
            if not state["online"]:
                raise httpx.ConnectError("offline")
            return await working(*args, **kwargs)

        monkeypatch.setattr(openmeteo_taps, name, flaky)
        return state

    return install


def test_failed_geocode_is_fetched_again_once_back_online(offline_then_online) -> None:
    state = offline_then_online("fetch_geocode_json_async")
    runtime = DemoRuntime()
    try:
        _tick_until(runtime, lambda: state["calls"] >= 2)
        runtime.tick_weather()
        assert runtime.get_header_temp() is None
        failed_calls = state["calls"]

        state["online"] = True
        _tick_until(runtime, lambda: runtime.get_header_temp() is not None)
        assert state["calls"] > failed_calls
        assert runtime.get_weather_snapshot("A").location_label == "Sydney"
    finally:
        runtime.close()


def test_failed_weather_fetch_is_fetched_again_once_back_online(offline_then_online) -> None:
    state = offline_then_online("fetch_weather_json_async")
    runtime = DemoRuntime()
    try:
        _tick_until(runtime, lambda: state["calls"] >= 2)
        runtime.tick_weather()
        assert runtime.get_header_temp() is None

        state["online"] = True
        _tick_until(runtime, lambda: runtime.get_header_temp() is not None)
    finally:
        runtime.close()


def test_failed_fetch_waits_before_retrying(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    async def offline(location: str, *, timeout_s: float = 5.0):
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(openmeteo_taps, "fetch_geocode_json_async", offline)
    runtime = DemoRuntime()
    try:
        _tick_until(runtime, lambda: calls >= 2)
        time.sleep(0.05)
        for _ in range(20):
            runtime.tick_weather()
        # One failed fetch per location (Sydney, Melbourne); no retry within the back-off.
        assert calls == 2
    finally:
        runtime.close()


@pytest.mark.parametrize("tap_class", [LocationToGeoTap, OpenMeteoWeatherTap])
def test_cancelled_fetch_is_not_cached(tap_class) -> None:
    async def never() -> dict:
        await asyncio.sleep(60)
        return {}

    tap = tap_class(WeatherGrips)
    tap._start_fetch("key", never())
    (future,) = tap._inflight.values()

    future.cancel()
    tap._drain_completed_fetches()

    assert tap._cache == {}
    assert tap._failed_until == {}
    assert tap._inflight == {}


def test_parse_geocode_payload_uses_first_result() -> None:
    lat, lng, label = parse_geocode_payload(
        {
            "results": [
                {
                    "latitude": -33.8688,
                    "longitude": 151.2093,
                    "name": "Sydney",
                }
            ]
        },
        fallback_label="Sydney",
    )

    assert lat == -33.8688
    assert lng == 151.2093
    assert label == "Sydney"


def test_parse_geocode_payload_falls_back_to_input_label() -> None:
    lat, lng, label = parse_geocode_payload({}, fallback_label="Nowhere")
    assert lat is None
    assert lng is None
    assert label == "Nowhere"


def test_parse_weather_payload_maps_current_hour_fields() -> None:
    payload = {
        "current_weather": {
            "time": "2026-03-09T05:00",
            "temperature": 24.7,
            "windspeed": 13.2,
            "winddirection": 92,
        },
        "hourly": {
            "time": ["2026-03-09T04:00", "2026-03-09T05:00"],
            "relativehumidity_2m": [70, 68],
            "precipitation_probability": [20, 40],
            "cloudcover": [30, 60],
            "uv_index": [2.1, 5.4],
        },
    }

    mapped = parse_weather_payload(payload)

    assert mapped["temp_c"] == 24.7
    assert mapped["wind_speed_kph"] == 13.2
    assert mapped["wind_dir"] == "E"
    assert mapped["humidity_pct"] == 68
    assert mapped["rain_pct"] == 40
    assert mapped["sunny_pct"] == 40
    assert mapped["uv_index"] == 5.4
