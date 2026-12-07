#@pyrolyze
# Adapted from Edifice's harmonic oscillator example.
# https://github.com/pyedifice/pyedifice/blob/master/examples/harmonic_oscillator.py
"""Bind oscillator GRIPs to native Qt controls and the chart."""

from PySide6.QtCore import Qt
from grip_pyrolyze import use_grip
from pyrolyze.api import pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as UI

from .model import CURVE, DAMPING, FRAME, FREQUENCY, PLAYING, OscillatorRuntime
from .widgets import oscillator_plot


@pyrolyze
def playback_controls(runtime: OscillatorRuntime) -> None:
    playing = use_grip(PLAYING, runtime.context)

    with UI.CQHBoxLayout(spacing=8):
        UI.CQPushButton(
            "Pause" if playing else "Play", minimumWidth=84,
            objectName="oscillator:play", on_clicked=runtime.toggle_playing,
        )
        UI.CQPushButton("Reset", minimumWidth=84, objectName="oscillator:reset", on_clicked=runtime.reset)


@pyrolyze
def parameter_controls(runtime: OscillatorRuntime) -> None:
    frequency = use_grip(FREQUENCY, runtime.context)
    damping = use_grip(DAMPING, runtime.context)

    with UI.CQHBoxLayout(spacing=24):
        with UI.CQVBoxLayout(spacing=4):
            UI.CQLabel(f"Angular frequency · {frequency / 20:.2f} rad/s")
            UI.CQSlider(
                Qt.Orientation.Horizontal, minimum=20, maximum=200, value=frequency,
                accessibleName="Angular frequency", objectName="oscillator:frequency",
                on_valueChanged=runtime.set_frequency,
            )
        with UI.CQVBoxLayout(spacing=4):
            UI.CQLabel(f"Damping · {damping / 100:.2f} s⁻¹")
            UI.CQSlider(
                Qt.Orientation.Horizontal, minimum=-300, maximum=0, value=damping,
                accessibleName="Damping", objectName="oscillator:damping",
                on_valueChanged=runtime.set_damping,
            )


@pyrolyze
def chart(runtime: OscillatorRuntime) -> None:
    curve = use_grip(CURVE, runtime.context)
    frame = use_grip(FRAME, runtime.context)

    oscillator_plot(curve, frame.displacement)
    UI.CQLabel(f"Elapsed {frame.elapsed:.2f} s  ·  Displacement {frame.displacement:+.3f}")


@pyrolyze
def oscillator(runtime: OscillatorRuntime) -> None:
    with UI.CQMainWindow(windowTitle="Harmonic Oscillator", minimumWidth=660, minimumHeight=450):
        with UI.CQWidget():
            with UI.CQVBoxLayout(spacing=12):
                playback_controls(runtime)
                chart(runtime)
                parameter_controls(runtime)
