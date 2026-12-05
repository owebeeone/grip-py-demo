from __future__ import annotations

import threading
import time

from PySide6.QtWidgets import QMainWindow
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QPushButton


def test_pyrolyze_demo_build_app_host_mounts_root_window() -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, runtime = build_app_host()
    try:
        assert isinstance(host.root_widget, QMainWindow)
        assert host.root_widget.windowTitle() == "Grip PyRolyze Demo"
        assert runtime.main_context is runtime.grok.main_presentation_context
        assert len(ctx.committed_ui()) == 1
    finally:
        host.close()
        ctx.close_app_contexts()


def test_pyrolyze_demo_initial_view_is_overview_and_tab_switches() -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, runtime = build_app_host()
    try:
        root = host.root_widget
        labels = [widget.text() for widget in root.findChildren(QLabel)]
        assert "Explore reactive data flow with GRIP" in labels
        root.findChild(QPushButton, "overview:clock").click()
        host.app.processEvents()
        host.app.processEvents()
        assert any(widget.text() == "Page size: 50" for widget in root.findChildren(QLabel))
        assert not any(text.startswith("Current weather provider:") for text in labels)

        runtime.set_tab("weather")
        host.app.processEvents()
        host.app.processEvents()

        labels = [widget.text() for widget in root.findChildren(QLabel)]
        assert any(text.startswith("Current weather provider:") for text in labels)
    finally:
        host.close()
        ctx.close_app_contexts()


def test_weather_location_dropdown_updates_and_retains_selection() -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, runtime = build_app_host()
    try:
        runtime.set_tab("weather")
        host.app.processEvents()
        host.app.processEvents()
        combo = host.root_widget.findChild(QComboBox, "weather:A:locations")
        assert combo is not None
        assert tuple(combo.itemText(i) for i in range(combo.count())) == tuple(runtime.location_options)
        target = next(option for option in runtime.location_options if option != combo.currentText())
        combo.setCurrentText(target)
        host.app.processEvents()
        host.app.processEvents()
        assert host.root_widget.findChild(QComboBox, "weather:A:locations") is combo
        assert combo.currentText() == target
        assert runtime.get_weather_location("A") == target
        assert combo.count() == len(runtime.location_options)
    finally:
        host.close()
        ctx.close_app_contexts()


def test_weather_provider_buttons_update_rendered_provider() -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, runtime = build_app_host()
    try:
        runtime.set_tab("weather")
        host.app.processEvents()
        host.app.processEvents()
        for provider in ("mock", "meteo", "mock"):
            host.root_widget.findChild(QPushButton, f"weather:provider:{provider}").click()
            host.app.processEvents()
            host.app.processEvents()
            assert runtime.get_weather_provider() == provider
            label = host.root_widget.findChild(QLabel, "weather:provider:label")
            assert label.text() == f"Current weather provider: {provider}"
    finally:
        host.close()
        ctx.close_app_contexts()


def test_build_app_host_makes_no_real_http_requests(real_http_requests: list[str]) -> None:
    from PySide6.QtTest import QTest

    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, runtime = build_app_host()
    try:
        runtime.set_tab("weather")
        deadline = time.monotonic() + 10
        while runtime.get_header_temp() is None and not real_http_requests and time.monotonic() < deadline:
            runtime.tick()
            QTest.qWait(20)
        assert real_http_requests == []
        assert runtime.get_header_temp() is not None
    finally:
        host.close()
        ctx.close_app_contexts()


def test_worker_flush_request_runs_on_ui_thread() -> None:
    from grip_pyrolyze_demo.main import build_app_host

    host, ctx, _runtime = build_app_host()
    calls: list[threading.Thread] = []
    try:
        worker = threading.Thread(
            target=lambda: ctx._flush_poster(
                lambda: calls.append(threading.current_thread())
            )
        )
        worker.start()
        worker.join(timeout=2)
        assert not worker.is_alive()
        assert calls == []
        host.app.processEvents()
        host.app.processEvents()
        assert calls == [threading.current_thread()]
    finally:
        host.close()
        ctx.close_app_contexts()
