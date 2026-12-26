"""Run the native desk. Install the sample distributions for the two-plugin example."""

import argparse
import asyncio
import os
from pathlib import Path

from pyrolyze.desktop import DEFAULT_DESKTOP_BACKEND

from grip_core import create_function_tap
from gryth import Plugin, ToolLink

from gryth_pyrolyze import Desktop, Navigation
from gryth_pyrolyze.appearance import WallpaperDownloads
from gryth_pyrolyze.storage import SessionStore
from gryth_pyrolyze.components import help_plugin, settings_plugin, welcome_plugin
from gryth_pyrolyze.shell import Item


def menu(document, select, access):
    return (
        Item("app", "heading", "Workspace · " + (document or "No document")),
        Item("new", "button", "Open Field notes", lambda: select("Field notes"),
             enabled=access.allows("Field notes")),
        Item(
            "clear",
            "button",
            "Clear active document",
            lambda: select(None),
            enabled=document is not None,
        ),
    )


def navigation(keys, select):
    rows = keys.key("demo.navigation")
    return Plugin(
        keys.plugin("demo.navigation"),
        navigation=rows,
        root_taps=lambda _: (create_function_tap(
            provides=[rows], home_param_grips=[keys.DOCUMENT, keys.EFFECTIVE_ACCESS],
            compute=lambda args: {rows: menu(args.get_home_param(keys.DOCUMENT), select,
                                             args.get_home_param(keys.EFFECTIVE_ACCESS))},
        ),),
    )


def build_desktop(backend, store, image_hosts, show_tab_chooser, grok=None):
    desk = Desktop(grok, backend=backend)
    if store:
        SessionStore(desk, store)
    if image_hosts:
        WallpaperDownloads(desk, image_hosts)
    if show_tab_chooser:
        desk.enable_tab_chooser()
    return desk


def example(backend, *, snapshot=None, show_tab_chooser=False, store=None, image_hosts=(), grok=None):
    import inspector
    import outline

    d = build_desktop(backend, store, image_hosts, show_tab_chooser, grok)
    d.configure_navigation(Navigation("Gryth", include_launchers=True, allow_debug=True))

    def setup(desk):
        desk.debug = True
        if desk.access.allows("Field notes"):
            desk.document("Field notes")
            desk.dispatch("example.outline.open")
        desk.open(ToolLink("welcome"))
        desk.settings()

    try:
        def select(doc):
            if doc is None or d.access.allows(doc):
                d.document(doc)

        d.add(lambda keys: navigation(keys, select))
        d.debug = True
        d.workspace.set("Field notes")
        for plugin in (welcome_plugin, settings_plugin, help_plugin, outline.plugin, inspector.plugin):
            d.add(plugin)
        d.setup = setup
        if snapshot is not None:
            d.restore(snapshot)
        elif not d.load():
            d.setup(d)
    except Exception:
        asyncio.run(d.shutdown())
        raise
    return d


def qt6():
    return main("qt6")


def tk():
    return main("tk")


def appkit():
    return main("appkit")


def main(backend=None):
    parser = argparse.ArgumentParser()
    if backend is None:
        parser.add_argument("backend", nargs="?", default=DEFAULT_DESKTOP_BACKEND)
        parser.add_argument("--example", action="store_true")
    else:
        parser.set_defaults(backend=backend, example=True)
    parser.add_argument("--seconds", "--smoke-seconds", type=float)
    parser.add_argument("--tab-chooser", action="store_true")
    parser.add_argument("--memory", action="store_true")
    parser.add_argument("--image-host", action="append", default=[])
    args = parser.parse_args()
    os.environ.setdefault("PYROLYZE_RUNTIME_MODE", "transactional")
    store = None if args.memory else Path.home() / ".gryth" / (args.backend + ".json")
    if args.example:
        from ._reload import run_example

        return run_example(example(args.backend, show_tab_chooser=args.tab_chooser,
                                   store=store, image_hosts=args.image_host), args.seconds)
    d = build_desktop(args.backend, store, args.image_host, args.tab_chooser)
    d.add(welcome_plugin)
    d.add(settings_plugin)
    d.add(help_plugin)
    if not d.load():
        d.open(ToolLink("welcome"))
    try:
        root = d.mount()
        try:
            return d.host.module.run(root, d.host, args.seconds)
        finally:
            d.save()
            d.host.close()
            root.close()
    finally:
        asyncio.run(d.shutdown())


if __name__ == "__main__":
    main()
