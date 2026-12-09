"""PyRolyze application entry point."""

from __future__ import annotations

import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from pyrolyze_qt6.native_host import _show_attached_window_chrome, create_host, reconcile_window_content
from pyrolyze.runtime import (
    AppContextKey,
    AppContextStore,
    DirectRenderContext,
    RenderContext,
    dirtyof,
    is_direct_mode,
)

from grip_pyrolyze import install_grip_session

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
    install_grip_session(store, runtime.grok, main_presentation_context=runtime.main_context)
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


def build_app_host() -> tuple[Any, RenderContext | DirectRenderContext, DemoRuntime]:
    runtime = DemoRuntime()
    host = create_host()
    store = _build_app_context_store(runtime, host.app)
    direct = is_direct_mode()
    ctx: RenderContext | DirectRenderContext
    if direct:
        def on_root_replaced(replaced: Any) -> None:
            if host.root_node is None:
                host.root_node = host.engine._to_widget_node(replaced)
            else:
                host.engine._sync_widget_node(host.root_node, replaced)
            host.root_widget = host.root_node.widget
            if host._shown and host.root_widget is not None:
                host.root_widget.show()
                _show_attached_window_chrome(host.root_widget)

        ctx = DirectRenderContext(
            engine=host.engine._engine,
            app_context_store=store,
            on_root_replaced=on_root_replaced,
        )
    else:
        ctx = RenderContext(app_context_store=store)
    inspector: DemoInspector | None = None

    def reconcile_host() -> None:
        if not direct:
            assert isinstance(ctx, RenderContext)
            reconcile_window_content(host, ctx.committed_ui())
        connect_editors(host.root_widget, runtime)
        runtime.release_unmounted_scopes()
        if inspector is not None:
            inspector.sync_page()

    def render_root() -> None:
        assert isinstance(ctx, RenderContext)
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
        try:
            if direct:
                ctx.unmount()
                host.root_node = None
        finally:
            runtime.close()

    cleanup_key = AppContextKey("Grip Pyrolyze demo", lambda _app: cleanup, close=lambda finish: finish())
    store.get(cleanup_key)
    ctx.set_flush_poster(dispatcher.post)
    try:
        if direct:
            assert isinstance(ctx, DirectRenderContext)
            mounted = ctx.mount(grip_pyrolyze_demo_app, runtime)
            host.root_node = host.engine._to_widget_node(mounted)
            host.root_widget = host.root_node.widget
        else:
            ctx.mount(render_root)
        reconcile_host()
        inspector = DemoInspector(host.root_widget, runtime)
        tick_timer.start()
    except Exception:
        ctx.close_app_contexts()
        raise
    return host, ctx, runtime


def install_signal_handlers(host: Any, ctx: RenderContext | DirectRenderContext) -> None:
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
