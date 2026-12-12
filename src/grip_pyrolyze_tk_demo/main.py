"""Run the GRIP and PyRolyze demo in the native Tk host."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from datetime import datetime
from queue import Empty, SimpleQueue
import signal
from tkinter import Event, TclError

from grip_pyrolyze import install_grip_session
from grip_pyrolyze_demo.panel_host import enable_panel_mounts
from pyrolyze.runtime import (
    AppContextKey,
    AppContextStore,
    DirectRenderContext,
    RenderContext,
    dirtyof,
    is_direct_mode,
)
from pyrolyze_tk.native_host import (
    NativeTkinterHost,
    _sync_direct_root,
    create_host,
    reconcile_window_content,
)

from grip_pyrolyze_demo.demo_runtime import DemoRuntime


def _build_app_host(
    initial_time: datetime | None,
) -> tuple[
    NativeTkinterHost,
    RenderContext | DirectRenderContext,
    DemoRuntime,
    Callable[[Callable[[], None]], None],
]:
    from .inspection import DemoInspector
    from .ui import grip_pyrolyze_tk_demo_app

    host = create_host("GRIP and PyRolyze Demo (Tk)")
    try:
        runtime = DemoRuntime(initial_time=initial_time)
    except BaseException:
        host.close()
        raise

    root = host.root
    store = AppContextStore(host_app=root)
    enable_panel_mounts(store, host.engine._engine)
    install_grip_session(store, runtime.grok, main_presentation_context=runtime.main_context)
    direct = is_direct_mode()
    ctx: RenderContext | DirectRenderContext
    if direct:
        ctx = DirectRenderContext(
            engine=host.engine._engine,
            app_context_store=store,
            on_root_replaced=lambda replaced: _sync_direct_root(host, replaced),
        )
    else:
        ctx = RenderContext(app_context_store=store)
    callbacks: SimpleQueue[Callable[[], None]] = SimpleQueue()
    active = True
    destroying = False
    drain_job: str | None = None
    tick_job: str | None = None
    inspector: DemoInspector | None = None

    def post(callback: Callable[[], None]) -> None:
        # GRIP notifications can originate on its async thread.
        if active:
            callbacks.put(callback)

    def reconcile() -> None:
        if not direct:
            assert isinstance(ctx, RenderContext)
            reconcile_window_content(host, ctx.committed_ui())
        runtime.release_unmounted_scopes()
        if inspector is not None:
            inspector.sync_page()

    def drain() -> None:
        nonlocal drain_job
        drain_job = None
        ran_callback = False
        try:
            for _ in range(64):
                if not active:
                    return
                try:
                    callback = callbacks.get_nowait()
                except Empty:
                    break
                callback()
                ran_callback = True
            if ran_callback and active:
                reconcile()
        finally:
            if active:
                drain_job = root.after(16, drain)

    def tick() -> None:
        nonlocal tick_job
        tick_job = None
        try:
            runtime.tick()
        finally:
            if active:
                tick_job = root.after(1000, tick)

    def cleanup() -> None:
        nonlocal active
        if not active:
            return
        active = False
        for job in (drain_job, tick_job):
            if job is not None:
                try:
                    root.after_cancel(job)
                except TclError:
                    pass
        with ExitStack() as close:
            close.callback(runtime.close)
            if not destroying:
                close.callback(host.close)
            if inspector is not None:
                close.callback(inspector.close_panel)
            try:
                ctx.unmount()
            finally:
                if direct:
                    # DirectRenderContext.unmount() owns native teardown; clear
                    # host.root_node so host.close() only destroys the Tk root.
                    host.root_node = None
                    host.root_widget = None

    def root_destroyed(event: Event) -> None:
        nonlocal destroying
        if event.widget is root and active:
            destroying = True
            host.root_node = None
            host.root_widget = None
            ctx.close_app_contexts()

    cleanup_key = AppContextKey(
        "GRIP and PyRolyze Tk demo", lambda _root: cleanup, close=lambda finish: finish(),
    )
    store.get(cleanup_key)
    ctx.set_flush_poster(post)
    try:
        inspector = DemoInspector(root, runtime)
        root.protocol("WM_DELETE_WINDOW", ctx.close_app_contexts)
        root.bind("<Destroy>", root_destroyed, add="+")
        if direct:
            assert isinstance(ctx, DirectRenderContext)
            mounted = ctx.mount(grip_pyrolyze_tk_demo_app, runtime, inspector.open_panel)
            _sync_direct_root(host, mounted)
        else:
            assert isinstance(ctx, RenderContext)
            ctx.mount(lambda: grip_pyrolyze_tk_demo_app._pyrolyze_meta._func(
                ctx, dirtyof(), runtime, inspector.open_panel,
            ))
        reconcile()
        drain_job = root.after(16, drain)
        tick_job = root.after(1000, tick)
    except BaseException:
        ctx.close_app_contexts()
        raise
    return host, ctx, runtime, post


def build_app_host(
    *, initial_time: datetime | None = None,
) -> tuple[NativeTkinterHost, RenderContext | DirectRenderContext, DemoRuntime]:
    host, ctx, runtime, _post = _build_app_host(initial_time)
    return host, ctx, runtime


def main() -> int:
    host, ctx, _runtime, post = _build_app_host(None)
    interrupted = None
    previous_handlers = {}

    def request_shutdown(number: int, _frame: object) -> None:
        nonlocal interrupted
        if interrupted is None:
            interrupted = number
            post(ctx.close_app_contexts)

    try:
        for number in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[number] = signal.signal(number, request_shutdown)
        result = host.run()
        return result if interrupted is None else 128 + interrupted
    finally:
        for number, handler in previous_handlers.items():
            signal.signal(number, handler)
        ctx.close_app_contexts()


if __name__ == "__main__":
    raise SystemExit(main())
