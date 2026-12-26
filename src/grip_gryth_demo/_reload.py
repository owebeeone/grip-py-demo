"""In-process reload for the standalone Gryth example only."""

import asyncio
import importlib
import sys
import traceback
from time import monotonic


def _detach_modules():
    # Use fresh module dictionaries so an import failure leaves live functions
    # intact. Do not disturb the compiler, event loops or native registrations.
    # Keep the shared gryth contracts, including the host's AccessPolicy type.
    packages = {"gryth_pyrolyze", "outline", "inspector"}
    return {
        name: sys.modules.pop(name)
        for name in tuple(sys.modules)
        # TAB is registered once per process. Keep the grip and its Binding
        # value type together while the old and replacement desks coexist.
        if name != "gryth_pyrolyze.binding"
        and (name == "grip_gryth_demo.cli" or name.partition(".")[0] in packages)
    }


def _placement(desk):
    window = next(v.window() for v in desk.host.views.values() if v.kind == "bar")
    return desk.host.module.placement(window)


def _prepare(desk):
    if not desk.authority_available:
        raise RuntimeError("access provider unavailable")
    snapshot = desk.snapshot()
    restore_window = _placement(desk)
    selections = {
        t.key: t.read(desk.keys.SELECTION)
        for t in desk.sessions.values()
        if t.tool_id == "example.outline.tree" and not t.retired
    }
    previous = _detach_modules()
    candidate = None
    try:
        importlib.invalidate_caches()
        from .cli import example

        candidate = example(
            desk.backend,
            show_tab_chooser=desk.show_tab_chooser,
            snapshot=snapshot,
            store=desk.store,
            image_hosts=desk.downloads.image_hosts if desk.downloads else (),
            grok=None if desk.owns_grok else desk.grok,
        )
        candidate.resume_drafts(desk)
        for tab in candidate.sessions.values():
            if tab.key in selections:
                tab.read(candidate.keys.SELECT_ITEM)(selections[tab.key])
        candidate.debug, candidate.collapsed = desk.debug, desk.collapsed
        root = candidate.mount()
        candidate.host.restore_window = restore_window
        return candidate, root
    except Exception:
        _detach_modules()
        sys.modules.update(previous)
        if candidate is not None:
            if candidate.host:
                candidate.host.close()
            asyncio.run(candidate.shutdown())
        raise


def run_example(desk, seconds=None):
    deadline = monotonic() + seconds if seconds else None
    try:
        root = desk.mount()
    except Exception:
        asyncio.run(desk.shutdown())
        raise
    count = 0
    while True:
        replacement = None

        def reload(desk=desk):
            nonlocal replacement
            if replacement or desk.resetting or desk.pending_floats:
                return
            try:
                replacement = _prepare(desk)
            except Exception as exc:
                traceback.print_exc()
                desk.host.reload_message = (
                    f"Reload failed ({type(exc).__name__}). Check console."
                )
                desk.changed()
                return
            desk.stop()

        desk.host.reload = reload
        if count:
            desk.host.reload_message = f"Reloaded · {count}"
        try:
            remaining = max(0.001, deadline - monotonic()) if deadline else None
            result = desk.host.module.run(root, desk.host, remaining)
        finally:
            desk.host.reload = None
            if not replacement:
                desk.save()
            desk.host.close()
            try:
                root.close()
            finally:
                asyncio.run(desk.shutdown())
        if not replacement:
            return result
        desk, root = replacement
        count += 1
