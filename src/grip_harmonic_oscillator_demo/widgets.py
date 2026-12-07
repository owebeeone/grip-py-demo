#@pyrolyze
"""Native chart widget with independent curve and marker updates."""

from frozendict import frozendict
from PySide6.QtGui import QPalette
import pyqtgraph as pg

from pyrolyze.api import UIElement, call_native, pyrolyze
from pyrolyze.backends.model import AccessorKind, ChildPolicy, PropMode, UiPropSpec, UiWidgetSpec

from .model import SAMPLE_TIMES


class OscillatorPlot(pg.PlotWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("oscillator:plot")
        self.setAccessibleName("Displacement over time")
        self.setAccessibleDescription("The orange ball shows the current displacement.")
        self.setMinimumHeight(300)

        palette = self.palette()
        background = palette.color(QPalette.ColorRole.Base)
        foreground = palette.color(QPalette.ColorRole.Text)
        self.setBackground(background)
        plot = self.getPlotItem()
        plot.setMouseEnabled(x=False, y=False)
        plot.setMenuEnabled(False)
        plot.hideButtons()
        plot.showGrid(x=True, y=True, alpha=0.22)
        plot.setLabel("bottom", "Time", units="s", color=foreground.name())
        plot.setLabel("left", "Displacement", color=foreground.name())
        plot.setRange(xRange=(SAMPLE_TIMES[0], SAMPLE_TIMES[-1]), yRange=(-1.12, 1.12), padding=0)
        for side in ("left", "bottom"):
            axis = plot.getAxis(side)
            axis.setPen(foreground)
            axis.setTextPen(foreground)

        self._times = list(SAMPLE_TIMES)
        self._curve = plot.plot(pen=pg.mkPen(foreground, width=2), antialias=True)
        self._ball = pg.ScatterPlotItem(size=16, brush=pg.mkBrush("#ed7b2d"), pen=pg.mkPen(background))
        self._ball.setObjectName("oscillator:ball")
        self._ball.setZValue(10)
        plot.addItem(self._ball)

    def set_curve(self, curve: tuple[float, ...]) -> None:
        self._curve.setData(self._times, list(curve))

    def set_displacement(self, displacement: float) -> None:
        self._ball.setData([0.35], [displacement])


_PLOT_KIND = "OscillatorPlot"
WIDGET_SPECS = {
    _PLOT_KIND: UiWidgetSpec(
        kind=_PLOT_KIND,
        mounted_type_name=f"{__name__}.OscillatorPlot",
        constructor_params=frozendict(),
        props=frozendict({
            name: UiPropSpec(
                name, None, PropMode.CREATE_UPDATE,
                setter_kind=AccessorKind.METHOD, setter_name=f"set_{name}",
            )
            for name in ("curve", "displacement")
        }),
        methods=frozendict(),
        child_policy=ChildPolicy.NONE,
    ),
}


@pyrolyze
def oscillator_plot(curve: tuple[float, ...], displacement: float) -> None:
    call_native(UIElement)(kind=_PLOT_KIND, props={"curve": curve, "displacement": displacement})
