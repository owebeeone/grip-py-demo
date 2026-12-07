"""GRIP state, clock, and derived values for a harmonic oscillator."""

from __future__ import annotations

import asyncio
from cmath import exp, sqrt
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from time import monotonic

from grip_core import (
    AsyncStreamTapParams,
    FunctionTapComputeArgs,
    Grip,
    GripRegistry,
    Grok,
    create_async_stream_multi_tap,
    create_atom_value_tap,
    create_function_tap,
)


@dataclass(frozen=True)
class Frame:
    elapsed: float
    displacement: float


@dataclass(frozen=True)
class _Settings:
    frequency: int = 40
    damping: int = -50

    @property
    def exponent(self) -> complex:
        angular_frequency = self.frequency / 20
        damping = self.damping / 100
        return (damping - sqrt(damping**2 - 4 * angular_frequency**2)) / 2


@dataclass(frozen=True)
class _State:
    settings: _Settings = _Settings()
    elapsed: float = 0.0
    started_at: float | None = None

    @property
    def playing(self) -> bool:
        return self.started_at is not None

    def elapsed_at(self, now: float) -> float:
        if self.started_at is None:
            return self.elapsed
        return self.elapsed + max(0.0, now - self.started_at)

    def toggle_playing(self) -> _State:
        now = monotonic()
        if self.playing:
            return replace(self, elapsed=self.elapsed_at(now), started_at=None)
        return replace(self, started_at=now)

    def reset(self, **settings: int) -> _State:
        return _State(
            settings=replace(self.settings, **settings) if settings else self.settings,
            started_at=monotonic() if self.playing else None,
        )


SAMPLE_TIMES = tuple(index * 10 / 199 for index in range(200))
_REGISTRY = GripRegistry()
_STATE = _REGISTRY.add("HarmonicOscillator.State", _State())
_SETTINGS = _REGISTRY.add("HarmonicOscillator.Settings", _Settings())
_TICK = _REGISTRY.add("HarmonicOscillator.Tick", 0.0)
FREQUENCY = _REGISTRY.add("HarmonicOscillator.Frequency", _Settings.frequency)
DAMPING = _REGISTRY.add("HarmonicOscillator.Damping", _Settings.damping)
PLAYING = _REGISTRY.add("HarmonicOscillator.Playing", False)
CURVE: Grip[tuple[float, ...]] = _REGISTRY.add("HarmonicOscillator.Curve", ())
FRAME = _REGISTRY.add("HarmonicOscillator.Frame", Frame(0.0, 1.0))


async def _ticks(_params: AsyncStreamTapParams, stopped: asyncio.Event) -> AsyncIterator[float]:
    while not stopped.is_set():
        await asyncio.sleep(0.02)
        yield monotonic()


def _control_values(params: FunctionTapComputeArgs) -> dict[Grip, object]:
    state = params.get_home_param(_STATE)
    return {
        FREQUENCY: state.settings.frequency,
        DAMPING: state.settings.damping,
        PLAYING: state.playing,
        _SETTINGS: state.settings,
    }


def _curve(params: FunctionTapComputeArgs) -> dict[Grip, object]:
    exponent = params.get_home_param(_SETTINGS).exponent
    return {CURVE: tuple(exp(exponent * timestamp).real for timestamp in SAMPLE_TIMES)}


def _frame(params: FunctionTapComputeArgs) -> dict[Grip, object]:
    state = params.get_home_param(_STATE)
    elapsed = state.elapsed_at(params.get_home_param(_TICK))
    return {FRAME: Frame(elapsed, exp(state.settings.exponent * elapsed).real)}


class OscillatorRuntime:
    """Own the oscillator graph and the actions bound by the controls."""

    def __init__(self) -> None:
        self.grok = Grok(_REGISTRY)
        self.context = self.grok.main_presentation_context
        self._state = create_atom_value_tap(_STATE)

        home = self.grok.main_home_context
        home.register_tap(self._state)
        home.register_tap(create_function_tap(
            provides=(FREQUENCY, DAMPING, PLAYING, _SETTINGS),
            home_param_grips=(_STATE,),
            compute=_control_values,
        ))
        home.register_tap(create_async_stream_multi_tap(
            provides=(_TICK,),
            home_param_grips=(_STATE,),
            request_key_of=lambda params: "playing" if params.home_params[_STATE].playing else None,
            subscribe=_ticks,
            map_event=lambda _params, timestamp: {_TICK: timestamp},
            cleanup_delay_ms=0,
        ))
        home.register_tap(create_function_tap(
            provides=(CURVE,),
            home_param_grips=(_SETTINGS,),
            compute=_curve,
        ))
        home.register_tap(create_function_tap(
            provides=(FRAME,),
            home_param_grips=(_STATE, _TICK),
            compute=_frame,
        ))

    def toggle_playing(self) -> None:
        self._state.update(_State.toggle_playing)

    def reset(self) -> None:
        self._state.update(_State.reset)

    def set_frequency(self, value: int) -> None:
        self._state.update(lambda state: state.reset(frequency=value))

    def set_damping(self, value: int) -> None:
        self._state.update(lambda state: state.reset(damping=value))

    def close(self) -> None:
        self.grok.close()
