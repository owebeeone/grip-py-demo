#@pyrolyze
"""Tk Magic Tabs edition of the GRIP demo."""

from __future__ import annotations

from functools import partial
import tkinter as tk
from tkinter import ttk

from grip_core.debug.snapshot import GraphModel
from grip_pyrolyze import use_grip
from grip_pyrolyze_tk_demo import ui
from grip_pyrolyze_tk_demo.inspection import DemoInspector, _add_scrollbars, _page_source
from pyrolyze.api import advertise_mount, keyed, mount, mount_key, pyrolyze, use_effect
from pyrolyze.magic_tabs import Arrangement, FloatingOutlet
from pyrolyze.runtime import AppContextStore
from pyrolyze.windows import Window, child_windows
from pyrolyze_tk.extensions.magic_tabs import DockedTabs, FloatingTab
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk
from pyrolyze_tk.native_host import mount_root

from .tk_gesture import TearOff
from .shared import DemoWorkbench, Session, Page, app, page_contents


class TkSession(Session):
    def attach(self, window: tk.Toplevel) -> None:
        TearOff(window, self.desk)

    def configure(self, store: AppContextStore) -> None:
        super().configure(store)
        self.on_close = store.host_app.quit


def _graph(runtime, parent: ttk.Frame) -> None:
    model = GraphModel(runtime.grok)
    inspector = DemoInspector(parent.winfo_toplevel(), runtime)
    toolbar = ttk.Frame(parent)
    toolbar.pack(fill="x", pady=6)
    body = ttk.Frame(parent)
    body.pack(fill="both", expand=True)
    tree = ttk.Treeview(body, columns=("value", "relationships"))
    for column, label, width in (
        ("#0", "Context or node", 220), ("value", "Value", 130), ("relationships", "Relationships", 240),
    ):
        tree.heading(column, text=label)
        tree.column(column, width=width, minwidth=75)
    _add_scrollbars(tree)

    def refresh() -> None:
        DemoInspector._display_graph(tree, model.refresh())

    def poll() -> None:
        nonlocal job
        if parent.winfo_viewable():
            refresh()
        job = parent.after(700, poll)

    def stop(event: tk.Event) -> None:
        if event.widget is parent:
            parent.after_cancel(job)

    ttk.Button(toolbar, text="Refresh", command=refresh).pack(side="left")
    ttk.Button(toolbar, text="Dump Graph", command=inspector.dump_graph).pack(side="left")
    job = parent.after_idle(poll)
    parent.bind("<Destroy>", stop, add="+")


def _source(name, parent: ttk.Frame) -> None:
    text = tk.Text(parent, wrap="none", font="TkFixedFont", width=45)
    text.insert("1.0", _page_source(name))
    text.configure(state="disabled")
    _add_scrollbars(text)


@pyrolyze
def graph_page(desk: DemoWorkbench) -> None:
    Tk.CTtkFrame(on_mount=partial(_graph, desk.runtime))


@pyrolyze
def source_page(desk: DemoWorkbench) -> None:
    runtime = desk.runtime
    name = use_grip(runtime.grips.CURRENT_TAB, runtime.main_context) or "overview"
    for current in keyed((name,), key=lambda item: item):
        Tk.CTtkFrame(on_mount=partial(_source, current))


@pyrolyze
def page(context: Page) -> None:
    with Tk.CFrame(padx=10, pady=8):
        with mount(Tk.mounts.pack(fill="x", pady=(0, 8))):
            page_contents(context)


@pyrolyze
def surface(desk: DemoWorkbench, arrangement: Arrangement) -> None:
    state = desk.visible(arrangement)
    use_effect(desk.sync_active, deps=(state.active,))
    runtime = desk.runtime
    temp = use_grip(runtime.weather_grips.WEATHER_TEMP_C, runtime.header_context)
    with Window(desk.session.title, width=1340, height=840, center=True,
                on_mount=desk.session.attach, on_close_requested=desk.session.on_close):
        with Tk.CFrame(padx=16, pady=12):
            with mount(Tk.mounts.pack(fill="x", pady=(0, 8))):
                with Tk.CTtkFrame():
                    with mount(Tk.mounts.pack(side="left")):
                        Tk.CTtkLabel(text="GRIP · Magic Tabs", font=("TkDefaultFont", 17, "bold"))
                    with mount(Tk.mounts.pack(side="right")):
                        Tk.CTtkLabel(text=f"Sydney temp {temp if temp is not None else '–'}°C")
            with mount(Tk.mounts.pack(fill="x", side="bottom", pady=(8, 0))):
                with Tk.CTtkFrame():
                    with mount(Tk.mounts.pack(side="left", padx=6)):
                        Tk.CTtkButton(text="Reset tabs", on_command=desk.session.reset)
                        Tk.CTtkButton(text=desk.float_label(state), on_command=desk.toggle_float)
                        Tk.CTtkLabel(text="Drag outside the window to float a tab. Drop at a pane edge to split.")
            with mount(Tk.mounts.pack(fill="both", expand=True)):
                with DockedTabs(desk, state):
                    for region in keyed(state.regions, key=lambda region: region.id):
                        for tab in keyed(region.tabs, key=lambda tab: tab.id):
                            advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)
        with mount(child_windows):
            FloatingOutlet(desk)
            for item in keyed(state.floating, key=lambda item: item):
                with FloatingTab(desk, item):
                    advertise_mount(item.tab.mount_name, target=mount_key(item.tab.mount_name), expose=True)


def run(args) -> int:
    session = TkSession("Tk", ui, page, graph_page, source_page, mock=args.mock, initial=args.tab)
    try:
        root = mount_root(app, session, surface, configure_store=session.configure)
        window = root.host.root

        def tick() -> None:
            session.runtime.tick()
            window.after(1000, tick)

        try:
            window.after(1000, tick)
            if args.smoke_seconds is not None:
                window.after(round(1000 * args.smoke_seconds), window.quit)
            return root.host.run()
        finally:
            root.close()
    finally:
        session.runtime.close()
