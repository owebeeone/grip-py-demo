"""Plain-Python services the Night Sky Planner UI is mounted with.

Everything here runs on the main thread. The UI receives one
``PlannerServices`` as its root argument, so tests can swap the clock and the
timer for deterministic ones.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from math import cos, pi
from pathlib import Path

Schedule = Callable[[float, Callable[[], None]], None]


def call_later(delay: float, callback: Callable[[], None]) -> None:
    from PyObjCTools import AppHelper

    AppHelper.callLater(delay, callback)


def default_capture_base() -> str:
    return str(Path.home() / 'Pictures' / 'Astrophotography')


def default_now() -> datetime:
    today = datetime.now()
    return today.replace(hour=22, minute=0, second=0, microsecond=0)


@dataclass
class PlannerServices:
    """The clock, timer and host hooks behind the planner."""

    now: Callable[[], datetime] = default_now
    schedule: Schedule = call_later
    capture_base: str = field(default_factory=default_capture_base)
    on_night_mode: Callable[[bool], None] = lambda enabled: None
    choose_folder: Callable[[str], str | None] = lambda current: None
    slew_frame_seconds: float = 0.04


class SlewDriver:
    """Animates the telescope pointing toward a target, one timer frame at a time.

    Every ``start`` or ``cancel`` bumps a generation number, so frames scheduled
    by an older slew notice they are stale and do nothing.
    """

    def __init__(self, services: PlannerServices) -> None:
        self._services = services
        self._generation = 0
        self.active = False

    def cancel(self) -> None:
        self._generation += 1
        self.active = False

    def start(self, origin: tuple[float, float], goal: tuple[float, float],
              set_pointing: Callable[[tuple[float, float]], None],
              on_done: Callable[[], None]) -> int:
        """Slew from ``origin`` to ``goal`` (azimuth, altitude); returns the frame count."""
        self._generation += 1
        generation = self._generation
        self.active = True
        start_az, start_alt = origin
        goal_az, goal_alt = goal
        turn = (goal_az - start_az + 180.0) % 360.0 - 180.0   # the short way round
        distance = max(abs(turn), abs(goal_alt - start_alt))
        frames = max(4, min(40, int(distance / 4.0) + 1))

        def frame(index: int) -> None:
            if generation != self._generation:
                return
            eased = (1.0 - cos(pi * index / frames)) / 2.0
            azimuth = (start_az + turn * eased) % 360.0
            altitude = start_alt + (goal_alt - start_alt) * eased
            set_pointing((round(azimuth, 2), round(altitude, 2)))
            if index == frames:
                self.active = False
                on_done()

        for index in range(1, frames + 1):
            self._services.schedule(self._services.slew_frame_seconds * index,
                                    lambda index=index: frame(index))
        return frames
