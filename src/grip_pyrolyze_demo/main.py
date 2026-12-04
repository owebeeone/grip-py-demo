"""PyRolyze application entry point."""

from __future__ import annotations

import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from pyrolyze_qt6.native_host import create_host, reconcile_window_content
from pyrolyze.runtime import AppContextKey, AppContextStore, RenderContext, dirtyof

from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY, GripPyrolyzeSession

if __package__ in {None, ""}:
    src_root = Path(__file__).resolve().parents[1]
    if str(src_root) not in sys.path:
        sys.path.insert(0, str(src_root))
    from grip_pyrolyze_demo.demo_runtime import DemoRuntime
    from grip_pyrolyze_demo.editors import connect_editors
    from grip_pyrolyze_demo.inspection import DemoInspector
    from grip_pyrolyze_demo.ui import grip_pyrolyze_demo_app
else:
    from .demo_runtime import DemoRuntime
    from .editors import connect_editors
    from .inspection import DemoInspector
    from .ui import grip_pyrolyze_demo_app


def _build_app_context_store(runtime: DemoRuntime, host_app: object | None) -> AppContextStore:
    store = AppContextStore(host_app=host_app)
    store._values[GRIP_PYROLYZE_SESSION_KEY] = GripPyrolyzeSession(
        grok=runtime.grok,
        main_home_context=runtime.grok.main_home_context,
        main_presentation_context=runtime.main_context,
        host_app=host_app,
    )
    store._creation_order.append(GRIP_PYROLYZE_SESSION_KEY)
    return store


class _UiFlushDispatcher(QObject):
    """Qt thread-affine signal receiver, rather than a passive state record."""

    requested = Signal(object)

    def __init__(self, reconcile: Callable[[], None]) -> None:
        super().__init__()
        self._reconcile = reconcile
        self.active = True
        self.requested.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def post(self, callback: Callable[[], None]) -> None:
        # Grip can notify from its async thread, which has no Qt event loop.
        self.requested.emit(callback)

    @Slot(object)
    def _deliver(self, callback: Callable[[], None]) -> None:
        if self.active:
            callback()
            self._reconcile()


def build_app_host() -> tuple[Any, RenderContext, DemoRuntime]:
    runtime = DemoRuntime()
    host = create_host()
    store = _build_app_context_store(runtime, host.app)
    ctx = RenderContext(app_context_store=store)
    inspector: DemoInspector | None = None

    def reconcile_host() -> None:
        reconcile_window_content(host, ctx.committed_ui())
        connect_editors(host.root_widget, runtime)
        runtime.release_unmounted_scopes()
        if inspector is not None:
            inspector.sync_page()

    def render_root() -> None:
        grip_pyrolyze_demo_app._pyrolyze_meta._func(ctx, dirtyof(), runtime)

    dispatcher = _UiFlushDispatcher(reconcile_host)
    tick_timer = QTimer(host.app)
    tick_timer.setInterval(1000)
    tick_timer.timeout.connect(runtime.tick)

    def cleanup() -> None:
        dispatcher.active = False
        tick_timer.stop()
        tick_timer.deleteLater()
        if inspector is not None:
            inspector.close_panel()
        runtime.close()

    cleanup_key = AppContextKey("Grip Pyrolyze demo", lambda _app: cleanup, close=lambda finish: finish())
    store.get(cleanup_key)
    ctx.set_flush_poster(dispatcher.post)
    try:
        ctx.mount(render_root)
        reconcile_host()
        inspector = DemoInspector(host.root_widget, runtime)
        tick_timer.start()
    except Exception:
        ctx.close_app_contexts()
        raise
    return host, ctx, runtime


def install_signal_handlers(host: Any, ctx: RenderContext) -> None:
    shutting_down = False

    def request_shutdown() -> None:
        nonlocal shutting_down
        if shutting_down:
            return
        shutting_down = True
        host.close()
        ctx.close_app_contexts()
        host.app.quit()

    def on_signal(_sig_num: int, _frame) -> None:
        QTimer.singleShot(0, request_shutdown)

    signal.signal(signal.SIGINT, on_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, on_signal)

    heartbeat = QTimer(host.app)
    heartbeat.setInterval(200)
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start()
    setattr(host.app, "_signal_heartbeat", heartbeat)


def main() -> int:
    host, ctx, _runtime = build_app_host()
    install_signal_handlers(host, ctx)
    try:
        return host.exec()
    finally:
        ctx.close_app_contexts()


if __name__ == "__main__":
    raise SystemExit(main())
