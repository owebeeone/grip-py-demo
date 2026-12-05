"""Exercise the compiled example pages, native editors, and scoped streams."""

from collections.abc import Callable
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPushButton


def wait_for(condition: Callable[[], bool], timeout: float = 3) -> None:
    deadline = monotonic() + timeout
    while not condition():
        if monotonic() >= deadline:
            raise AssertionError("demo update did not arrive")
        QTest.qWait(10)


def test_overview_buttons_navigate_to_each_example():
    from grip_pyrolyze_demo.main import build_app_host

    host, context, runtime = build_app_host()
    try:
        root = host.root_widget
        for tab, marker in (
            ("clock", "clock:page_size"),
            ("calc", "calc:display"),
            ("weather", "weather:provider:label"),
            ("coins", "coins:A:price"),
        ):
            root.findChild(QPushButton, f"overview:{tab}").click()
            wait_for(lambda: root.findChild(QLabel, marker) is not None)
            assert runtime.get_tab() == tab
            root.findChild(QPushButton, "tabs:overview").click()
            wait_for(lambda: root.findChild(QLabel, "overview:title") is not None)
    finally:
        host.close()
        context.close_app_contexts()


def test_editors_preserve_drafts_and_publish_derived_values():
    from grip_pyrolyze_demo.main import build_app_host

    host, context, runtime = build_app_host()
    try:
        runtime.set_tab("clock")
        root = host.root_widget
        wait_for(lambda: root.findChild(QLineEdit, "clock:count") is not None)
        count = root.findChild(QLineEdit, "clock:count")
        count.selectAll()
        QTest.keyClicks(count, "-")
        host.app.processEvents()
        assert count.text() == "-"
        assert runtime.get_count() == 1
        QTest.keyClicks(count, "2")
        wait_for(lambda: root.findChild(QLabel, "clock:time") is not None)
        assert runtime.get_count() == -2
        assert count.text() == "-2"
        QTest.keyClick(count, Qt.Key.Key_Return)

        description = root.findChild(QLineEdit, "clock:description")
        description.selectAll()
        QTest.keyClicks(description, "hello world")
        description.setCursorPosition(5)
        slug = root.findChild(QLabel, "description:slug")
        stats = root.findChild(QLabel, "description:stats")
        wait_for(lambda: slug.text() == "Computed slug: hello-world")
        assert description.text() == "hello world"
        assert description.cursorPosition() == 5
        assert runtime.get_description() == "HELLO WORLD"
        wait_for(lambda: stats.text() == "Text statistics: 2 words · 11 characters")
        QTest.keyClick(description, Qt.Key.Key_Return)
        assert description.text() == "HELLO WORLD"
    finally:
        host.close()
        context.close_app_contexts()


def test_coins_receive_mock_updates_and_release_independent_scopes():
    from grip_pyrolyze_demo.main import build_app_host

    host, context, runtime = build_app_host()
    try:
        runtime.set_tab("coins")
        root = host.root_widget
        wait_for(lambda: root.findChild(QComboBox, "coins:A:product") is not None)
        scopes = runtime.coins
        assert scopes is not None
        first = root.findChild(QComboBox, "coins:A:product")
        second = root.findChild(QComboBox, "coins:B:product")
        assert first.currentText() == "BTC-USD"
        assert second.currentText() == "ETH-USD"
        first_price = root.findChild(QLabel, "coins:A:price")
        second_price = root.findChild(QLabel, "coins:B:price")
        wait_for(lambda: "$" in first_price.text() and "$" in second_price.text())
        previous_price = first_price.text()
        first.setCurrentText("SOL-USD")
        wait_for(lambda: "$" in first_price.text() and first_price.text() != previous_price)
        assert first.currentText() == "SOL-USD"
        assert second.currentText() == "ETH-USD"

        consumers = [column.get_grip_consumer_context() for column in scopes.contexts.values()]
        runtime.set_tab("overview")
        wait_for(lambda: runtime.coins is None)
        assert scopes.contexts == {}
        for consumer in consumers:
            assert consumer.get_live_drip_for_grip(scopes.grips.COIN_PRICE_USD) is None
        runtime.set_tab("coins")
        wait_for(lambda: root.findChild(QComboBox, "coins:A:product") is not None)
        assert runtime.coins is not scopes
        assert root.findChild(QComboBox, "coins:A:product").currentText() == "BTC-USD"
    finally:
        host.close()
        context.close_app_contexts()
