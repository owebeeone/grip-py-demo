#@pyrolyze
"""Demo-local Qt widgets for the chart, curves, and ticker input."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from frozendict import frozendict
from PySide6.QtCore import QEvent, QObject, QSize, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QWidget
import pyqtgraph as pg

from pyrolyze.api import UIElement, call_native, pyrolyze
from pyrolyze.backends.model import (
    AccessorKind,
    ChildPolicy,
    EventPayloadPolicy,
    MountPointSpec,
    PropMode,
    TypeRef,
    UiEventSpec,
    UiParamSpec,
    UiPropSpec,
    UiWidgetSpec,
)
from pyrolyze_qt6.generated_library import PySide6UiLibrary

from .model import Curve


_PALETTE = {
    "Blue": "#347cd2",
    "Orange": "#c66a3d",
    "Green": "#00917d",
    "Purple": "#9963ce",
    "Gold": "#ad7c0d",
}
COLOR_NAMES = tuple(_PALETTE)


class SeriesScrollArea(QScrollArea):
    """Fit the controls to their current rows and scroll a longer list."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("financial:series")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMaximumHeight(128)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        content = self.widget()
        if content is not None:
            hint.setHeight(min(content.sizeHint().height(), self.maximumHeight()))
        return hint

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        hint.setHeight(self.sizeHint().height())
        return hint

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        handled = super().eventFilter(watched, event)
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return handled


class FinancialPlot(pg.PlotWidget):
    def __init__(self) -> None:
        super().__init__(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        self.setObjectName("financial:plot")
        self.setMinimumHeight(350)
        palette = self.palette()
        foreground = palette.color(QPalette.ColorRole.Text)
        self.setBackground(palette.color(QPalette.ColorRole.Base))
        self.showGrid(x=True, y=True, alpha=0.22)
        self.addLegend(labelTextColor=foreground)
        for side in ("left", "bottom"):
            axis = self.getAxis(side)
            axis.setTextPen(foreground)
            axis.setPen(foreground)

    def set_metric(self, metric: str) -> None:
        self.setLabel("left", metric)

    def sync_curves(self, curves: list[FinancialCurve]) -> None:
        desired = set(curves)
        retained = []
        for item in self.listDataItems():
            if item in desired:
                retained.append(item)
            else:
                self.removeItem(item)

        # The legend follows attachment order, so leave the matching prefix attached.
        prefix = 0
        for current, wanted in zip(retained, curves):
            if current is not wanted:
                break
            prefix += 1
        for item in retained[prefix:]:
            self.removeItem(item)
        for item in curves[prefix:]:
            self.addItem(item)


class FinancialCurve(pg.PlotDataItem):
    def set_curve(self, curve: Curve) -> None:
        color = _PALETTE[COLOR_NAMES[curve.color]]
        self.setData(list(curve.dates), list(curve.values), pen=pg.mkPen(color, width=2))


class TickerInput(QWidget):
    submitted = Signal(str)

    def __init__(self, *, key: int) -> None:
        super().__init__()
        self._edit = QLineEdit(self)
        self._edit.setObjectName(f"series:{key}:ticker")
        self._edit.setPlaceholderText("Ticker, e.g. AAPL")
        self._edit.setAccessibleName("Ticker")
        self._edit.setMaxLength(24)
        load = QPushButton("Load", self)
        load.setObjectName(f"series:{key}:load")
        self._edit.returnPressed.connect(self._submit)
        load.clicked.connect(self._submit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._edit)
        layout.addWidget(load)

    def set_symbol(self, symbol: str) -> None:
        if self._edit.text() != symbol:
            self._edit.setText(symbol)

    def _submit(self) -> None:
        symbol = self._edit.text().strip().upper()
        self.set_symbol(symbol)
        self.submitted.emit(symbol)


def _updated_prop(name: str, setter: str) -> UiPropSpec:
    return UiPropSpec(
        name, None, PropMode.CREATE_UPDATE, setter_kind=AccessorKind.METHOD, setter_name=setter
    )


_PLOT_KIND = "FinancialPlot"
_CURVE_KIND = "FinancialCurve"
_TICKER_KIND = "FinancialTickerInput"
_SERIES_KIND = "FinancialSeriesScrollArea"
_CURVES_MOUNT = MountPointSpec(
    name="curves", accepted_produced_type=TypeRef(_CURVE_KIND), sync_method_name="sync_curves",
)

WIDGET_SPECS = {
    _SERIES_KIND: replace(
        PySide6UiLibrary.WIDGET_SPECS["QScrollArea"],
        kind=_SERIES_KIND,
        mounted_type_name=f"{__name__}.SeriesScrollArea",
    ),
    _PLOT_KIND: UiWidgetSpec(
        kind=_PLOT_KIND,
        mounted_type_name=f"{__name__}.FinancialPlot",
        constructor_params=frozendict(),
        props=frozendict(metric=_updated_prop("metric", "set_metric")),
        methods=frozendict(),
        child_policy=ChildPolicy.ORDERED,
        mount_points=frozendict(curves=_CURVES_MOUNT),
        default_child_mount_point_name="curves",
        default_attach_mount_point_names=("curves",),
    ),
    _CURVE_KIND: UiWidgetSpec(
        kind=_CURVE_KIND,
        mounted_type_name=f"{__name__}.FinancialCurve",
        constructor_params=frozendict(label=UiParamSpec("label", None)),
        props=frozendict(
            curve=_updated_prop("curve", "set_curve"),
            label=UiPropSpec("label", None, PropMode.CREATE_ONLY_REMOUNT, constructor_name="name"),
        ),
        methods=frozendict(),
        child_policy=ChildPolicy.NONE,
    ),
    _TICKER_KIND: UiWidgetSpec(
        kind=_TICKER_KIND,
        mounted_type_name=f"{__name__}.TickerInput",
        constructor_params=frozendict(key=UiParamSpec("key", None)),
        props=frozendict(
            key=UiPropSpec("key", None, PropMode.CREATE_ONLY_REMOUNT, constructor_name="key"),
            symbol=_updated_prop("symbol", "set_symbol"),
        ),
        methods=frozendict(),
        child_policy=ChildPolicy.NONE,
        events=frozendict(
            on_submitted=UiEventSpec("on_submitted", "submitted", EventPayloadPolicy.FIRST_ARG),
        ),
    ),
}


@pyrolyze
def series_panel() -> None:
    call_native(UIElement)(kind=_SERIES_KIND, props={})


@pyrolyze
def plot_widget(metric: str) -> None:
    call_native(UIElement)(kind=_PLOT_KIND, props={"metric": metric})


@pyrolyze
def plot_curve(curve: Curve) -> None:
    call_native(UIElement)(kind=_CURVE_KIND, props={"curve": curve, "label": curve.label})


@pyrolyze
def ticker_field(symbol: str, change: Callable[[str], None], key: int) -> None:
    call_native(UIElement)(
        kind=_TICKER_KIND, props={"key": key, "symbol": symbol, "on_submitted": change},
    )
