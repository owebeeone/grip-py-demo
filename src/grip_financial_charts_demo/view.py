#@pyrolyze
# Adapted from Edifice's financial charts example.
# https://github.com/pyedifice/pyedifice/blob/master/examples/financial_charts.py
"""Render the chart GRIPs as native Qt controls and curves."""

from PySide6.QtCore import QMargins, Qt as QtFlags
from PySide6.QtWidgets import QSizePolicy

from grip_pyrolyze import use_grip
from pyrolyze.api import keyed, pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt

from .model import (
    CURVE,
    HISTORY_STATUS,
    METRIC,
    METRIC_LABEL,
    METRICS,
    ROWS,
    SERIES,
    ChartRuntime,
    SeriesRow,
)
from .widgets import COLOR_NAMES, plot_curve, plot_widget, series_panel, ticker_field


TRANSFORMS = ("Raw", "EMA")


@pyrolyze
def series_controls(row: SeriesRow, runtime: ChartRuntime) -> None:
    series = use_grip(SERIES, row.context)
    status = use_grip(HISTORY_STATUS, row.context)

    with Qt.CQWidget(sizePolicy=QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)):
        with Qt.CQHBoxLayout(contentsMargins=QMargins(), spacing=6):
            ticker_field(
                series.symbol, lambda symbol: runtime.update_series(row.key, symbol=symbol), row.key,
            )
            Qt.CQLabel(
                status, textFormat=QtFlags.TextFormat.PlainText, maximumWidth=220, toolTip=status,
                objectName=f"series:{row.key}:status",
            )
            Qt.CQComboBox(
                items=COLOR_NAMES, currentIndex=series.color, accessibleName="Series color",
                objectName=f"series:{row.key}:color",
                on_activated=lambda index: runtime.update_series(row.key, color=index),
            )
            Qt.CQComboBox(
                items=TRANSFORMS, currentIndex=series.transform, accessibleName="Transform",
                objectName=f"series:{row.key}:transform",
                on_activated=lambda index: runtime.update_series(row.key, transform=index),
            )
            if series.transform == 1:
                Qt.CQSpinBox(
                    minimum=1, maximum=90, value=series.half_life, suffix=" bars",
                    accessibleName="EMA half-life", toolTip="Exponential moving average half-life",
                    keyboardTracking=False, objectName=f"series:{row.key}:half-life",
                    on_valueChanged=lambda value: runtime.update_series(row.key, half_life=value),
                )
            Qt.CQPushButton(
                "Remove", objectName=f"series:{row.key}:remove",
                on_clicked=lambda: runtime.remove_series(row.key),
            )


@pyrolyze
def render_curve(row: SeriesRow) -> None:
    curve = use_grip(CURVE, row.context)
    if curve is not None:
        plot_curve(curve)


@pyrolyze
def financial_charts(runtime: ChartRuntime, source_label: str) -> None:
    rows = use_grip(ROWS, runtime.context)
    metric = use_grip(METRIC, runtime.context)
    metric_label = use_grip(METRIC_LABEL, runtime.context)

    with Qt.CQMainWindow(windowTitle="Financial Charts", minimumWidth=820, minimumHeight=580):
        with Qt.CQWidget():
            with Qt.CQVBoxLayout():
                with Qt.CQHBoxLayout():
                    Qt.CQLabel(source_label)
                    Qt.CQComboBox(
                        items=METRICS, currentIndex=metric, accessibleName="Chart metric",
                        objectName="financial:metric", on_activated=runtime.set_metric,
                    )
                    Qt.CQPushButton("Add series", objectName="financial:add", on_clicked=runtime.add_series)
                if rows:
                    with series_panel():
                        with Qt.CQWidget():
                            with Qt.CQVBoxLayout(
                                contentsMargins=QMargins(), spacing=4, alignment=QtFlags.AlignmentFlag.AlignTop,
                            ):
                                for row in keyed(rows, key=lambda row: row.key):
                                    series_controls(row, runtime)
                with plot_widget(metric_label):
                    for row in keyed(rows, key=lambda row: row.key):
                        render_curve(row)
