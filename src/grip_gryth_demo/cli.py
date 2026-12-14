"""Run the native desk. Install the sample distributions for the two-plugin example."""

import argparse
import asyncio
import os
from pathlib import Path

from pyrolyze.desktop import DEFAULT_DESKTOP_BACKEND

from gryth import ToolLink

from gryth_pyrolyze import Desktop, Navigation
from gryth_pyrolyze.components import help_plugin, settings_plugin, welcome_plugin
from gryth_pyrolyze.shell import Item


def menu(d):
    return [
        Item("app", "heading", "Workspace · " + (d.document_id or "No document")),
        Item("new", "button", "Open Field notes", lambda: d.document("Field notes")),
        Item(
            "clear",
            "button",
            "Clear active document",
            lambda: d.document(None),
            enabled=d.document_id is not None,
        ),
        *d.host.launchers(),
    ]


def example(backend, *, snapshot=None, **options):
    import inspector
    import outline

    d = Desktop(
        backend=backend,
        navigation=Navigation("Gryth", navigation=menu, allow_debug=True),
        **options,
    )
    def setup(desk):
        desk.debug = True
        desk.document("Field notes")
        desk.dispatch("example.outline.open")
        desk.open(ToolLink("welcome"))
        desk.settings()

    try:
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
    options = dict(
        store=None
        if args.memory
        else Path.home() / ".gryth" / (args.backend + ".json"),
        image_hosts=args.image_host,
        show_tab_chooser=args.tab_chooser,
    )
    if args.example:
        from ._reload import run_example

        return run_example(example(args.backend, **options), args.seconds)
    d = Desktop(backend=args.backend, **options)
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
