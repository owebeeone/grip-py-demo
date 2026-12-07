"""Exercise history updates through GRIP and the native chart."""

from collections.abc import Callable
from threading import Event
from time import monotonic

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPushButton, QScrollArea

from grip_financial_charts_demo.history import History
from grip_financial_charts_demo.main import build_app_root
from grip_financial_charts_demo.model import ChartRuntime


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = monotonic() + 3
    while not condition():
        if monotonic() >= deadline:
            pytest.fail("financial chart update did not arrive")
        QTest.qWait(10)


def test_chart_ignores_history_for_a_replaced_ticker() -> None:
    pg = pytest.importorskip("pyqtgraph")
    initial_started = Event()
    initial_release = Event()
    initial_finished = Event()
    requests: list[str] = []
    dates = (1735689600.0, 1735776000.0)
    replacement = History(dates, (3.0, 6.0), (50.0, 70.0))

    def source(symbol: str) -> History:
        requests.append(symbol)
        if symbol == "AAPL":
            initial_started.set()
            initial_release.wait(timeout=5)
            initial_finished.set()
            return History(dates, (100.0, 200.0), (10.0, 20.0))
        assert symbol == "MSFT"
        return replacement

    runtime = ChartRuntime(source)
    try:
        root = build_app_root(runtime, "Test history")
        try:
            root.host.show()
            window = root.widget
            plot = window.findChild(pg.PlotWidget, "financial:plot")
            series_panel = window.findChild(QScrollArea, "financial:series")

            def plotted() -> list[tuple[str, tuple[float, ...]]]:
                return [(item.name(), tuple(item.yData)) for item in plot.listDataItems()]

            wait_for(initial_started.is_set)
            ticker = window.findChild(QLineEdit, "series:1:ticker")
            ticker.selectAll()
            QTest.keyClicks(ticker, "msft")
            QTest.keyClick(ticker, Qt.Key.Key_Return)
            wait_for(lambda: plotted() == [("MSFT", replacement.close)])

            initial_release.set()
            wait_for(initial_finished.is_set)
            metric = window.findChild(QComboBox, "financial:metric")
            metric.activated.emit(1)
            wait_for(lambda: plotted() == [("MSFT", replacement.volume)])

            window.findChild(QPushButton, "financial:add").click()
            wait_for(lambda: window.findChild(QLineEdit, "series:2:ticker") is not None)
            second_ticker = window.findChild(QLineEdit, "series:2:ticker")
            QTest.keyClicks(second_ticker, "msft")
            window.findChild(QPushButton, "series:2:load").click()
            wait_for(lambda: plotted() == [("MSFT", replacement.volume)] * 2)

            for key in (1, 2):
                field = window.findChild(QLineEdit, f"series:{key}:ticker")
                status = window.findChild(QLabel, f"series:{key}:status")
                ticker_y = field.mapTo(window, field.rect().center()).y()
                status_y = status.mapTo(window, status.rect().center()).y()
                assert abs(ticker_y - status_y) <= 3
            wait_for(lambda: series_panel.height() == series_panel.widget().sizeHint().height())

            window.findChild(QPushButton, "series:1:remove").click()
            wait_for(lambda: plotted() == [("MSFT", replacement.volume)])
            assert requests == ["AAPL", "MSFT"]
            assert window.findChild(pg.PlotWidget, "financial:plot") is plot
        finally:
            root.close()
    finally:
        initial_release.set()
        runtime.close()
