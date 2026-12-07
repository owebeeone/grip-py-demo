"""Verify the oscillator GRIPs reach the native controls, curve, and marker."""

from collections.abc import Callable
from time import monotonic

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QSlider


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = monotonic() + 3
    while not condition():
        if monotonic() >= deadline:
            pytest.fail("oscillator update did not arrive")
        QTest.qWait(10)


def test_controls_drive_the_retained_plot_and_animated_marker() -> None:
    pg = pytest.importorskip("pyqtgraph")
    from grip_harmonic_oscillator_demo.main import build_app_root
    from grip_harmonic_oscillator_demo.model import FRAME, OscillatorRuntime

    runtime = OscillatorRuntime()
    try:
        root = build_app_root(runtime)
        try:
            window = root.widget
            plot = window.findChild(pg.PlotWidget, "oscillator:plot")
            curve = next(item for item in plot.listDataItems() if isinstance(item, pg.PlotDataItem))
            marker = next(item for item in plot.getPlotItem().items if isinstance(item, pg.ScatterPlotItem))
            frame = runtime.context.get_grok().query(FRAME, runtime.context)

            initial_curve = tuple(curve.yData)
            assert len(initial_curve) == 200
            frequency = window.findChild(QSlider, "oscillator:frequency")
            damping = window.findChild(QSlider, "oscillator:damping")
            assert (frequency.minimum(), frequency.maximum(), frequency.value()) == (20, 200, 40)
            assert (damping.minimum(), damping.maximum(), damping.value()) == (-300, 0, -50)
            frequency.setValue(100)
            wait_for(lambda: tuple(curve.yData) != initial_curve)
            changed_curve = tuple(curve.yData)

            play = window.findChild(QPushButton, "oscillator:play")
            play.click()
            wait_for(lambda: frame.get().elapsed >= 0.05 and marker.getData()[1][0] < 0.99)
            assert tuple(curve.yData) == changed_curve
            play.click()
            wait_for(lambda: play.text() == "Play")
            QTest.qWait(60)
            paused = frame.get()
            QTest.qWait(60)
            assert frame.get() == paused

            window.findChild(QPushButton, "oscillator:reset").click()
            wait_for(lambda: frame.get().elapsed == 0 and marker.getData()[1][0] == 1)
            assert window.findChild(pg.PlotWidget, "oscillator:plot") is plot
        finally:
            root.close()
    finally:
        runtime.close()
