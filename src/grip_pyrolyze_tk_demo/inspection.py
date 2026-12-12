"""Tk views of the demo's live GRIP graph and the current example's source."""

from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from grip_core.debug.snapshot import GraphFrame, GraphModel, GraphRow
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import TabName
from grip_pyrolyze_demo.source_view import panel_source, _PROVIDERS, _UI_FUNCTIONS, _source


_GRAPH_REFRESH_MS = 700
_TK_BINDINGS = {
    "clock": ("bind_editor",),
    "weather": ("bind_choice",),
    "coins": ("bind_choice",),
}


def _page_source(tab: TabName) -> str:
    if tab == "panels":
        return panel_source(__package__)
    package = "grip_pyrolyze_tk_demo"
    sources = [(package, "ui.py", _UI_FUNCTIONS[tab])]
    if tab in _TK_BINDINGS:
        sources.append((package, "bindings.py", _TK_BINDINGS[tab]))
    sources.extend(
        entry for entry in _PROVIDERS[tab] if entry[:2] != ("grip_pyrolyze_demo", "editors.py")
    )
    return "\n\n".join(
        f"# {package.replace('.', '/')}/{name}\n{_source(package, name, definitions)}"
        for package, name, definitions in sources
    )


def _add_scrollbars(widget: tk.Text | ttk.Treeview) -> None:
    frame = widget.master
    vertical = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=widget.xview)
    widget.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    widget.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)


@dataclass(frozen=True, slots=True)
class _Panel:
    window: tk.Toplevel
    notebook: ttk.Notebook
    graph_tab: ttk.Frame
    tree: ttk.Treeview
    summary: ttk.Label
    source: tk.Text


class DemoInspector:
    """Inspect a demo from the Tk event loop while its panel is open."""

    def __init__(self, window: tk.Tk, runtime: DemoRuntime) -> None:
        self._root = window
        self._runtime = runtime
        self._model = GraphModel(runtime.grok)
        self._panel: _Panel | None = None
        self._frame: GraphFrame | None = None
        self._source_tab: TabName | None = None
        self._timer: str | None = None

    def open_panel(self) -> None:
        panel = self._panel
        if panel is not None:
            panel.window.deiconify()
            panel.window.lift()
            return

        window = tk.Toplevel(self._root, name="grip_inspector")
        window.title("GRIP demo inspector")
        window.geometry("900x520")
        window.minsize(560, 300)
        window.protocol("WM_DELETE_WINDOW", self.close_panel)
        window.bind("<Destroy>", self._panel_destroyed)

        notebook = ttk.Notebook(window, name="sections")
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        graph_tab = ttk.Frame(notebook, name="graph", padding=8)
        source_tab = ttk.Frame(notebook, name="source", padding=8)
        notebook.add(graph_tab, text="Live GRIP graph")
        notebook.add(source_tab, text="Example source")

        controls = ttk.Frame(graph_tab)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Button(controls, text="Refresh", command=self._refresh_graph).pack(side="left", padx=(0, 6))
        ttk.Button(controls, text="Dump Graph", command=self.dump_graph).pack(side="left", padx=(0, 10))
        summary = ttk.Label(controls)
        summary.pack(side="left", fill="x", expand=True)

        graph_body = ttk.Frame(graph_tab, name="body")
        graph_body.pack(fill="both", expand=True)
        tree = ttk.Treeview(graph_body, name="tree", columns=("value", "relationships"))
        for key, title, width in (
            ("#0", "Context or node", 275),
            ("value", "Value", 160),
            ("relationships", "Relationships", 320),
        ):
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=90)
        _add_scrollbars(tree)

        source = tk.Text(source_tab, name="code", wrap="none", font="TkFixedFont", state="disabled")
        _add_scrollbars(source)

        self._panel = _Panel(window, notebook, graph_tab, tree, summary, source)
        self.sync_page()
        self._refresh_graph()
        self._timer = window.after(_GRAPH_REFRESH_MS, self._poll_graph)

    def sync_page(self) -> None:
        panel = self._panel
        if panel is None:
            return
        tab = self._runtime.get_tab()
        if tab == self._source_tab:
            return
        code = _page_source(tab)
        panel.source.configure(state="normal")
        panel.source.delete("1.0", "end")
        panel.source.insert("1.0", code)
        panel.source.configure(state="disabled")
        self._source_tab = tab

    def close_panel(self) -> None:
        if self._panel is not None:
            self._panel.window.destroy()

    def _panel_destroyed(self, event: tk.Event) -> None:
        panel = self._panel
        if panel is None or event.widget is not panel.window:
            return
        self._panel = None
        if self._timer is not None:
            panel.window.after_cancel(self._timer)
            self._timer = None
        self._frame = None
        self._source_tab = None

    def dump_graph(self) -> None:
        panel = self._panel
        parent = panel.window if panel is not None else self._root
        path = filedialog.asksaveasfilename(
            parent=parent, title="Dump Graph", initialfile="grip-graph.json",
            defaultextension=".json", filetypes=(("JSON", "*.json"), ("All files", "*")),
        )
        if path:
            try:
                self._model.refresh().write_json(Path(path))
            except (OSError, ValueError) as error:
                messagebox.showwarning("Graph could not be saved", str(error), parent=parent)

    def _poll_graph(self) -> None:
        panel = self._panel
        self._timer = None
        if panel is None:
            return
        if panel.window.winfo_viewable() and panel.notebook.select() == str(panel.graph_tab):
            self._refresh_graph()
        self._timer = panel.window.after(_GRAPH_REFRESH_MS, self._poll_graph)

    def _refresh_graph(self) -> None:
        panel = self._panel
        if panel is None:
            return
        previous = self._frame
        frame = self._model.refresh()
        if previous is None or frame.contexts != previous.contexts or frame.changed_values != previous.changed_values:
            self._display_graph(panel.tree, frame)
        summary = frame.snapshot.summary
        panel.summary.configure(text=(
            f"{summary.live_context_count} contexts · {summary.tap_count} providers · "
            f"{summary.drip_count} consumers · {len(frame.changed_values)} changed"
        ))
        self._frame = frame

    @staticmethod
    def _display_graph(tree: ttk.Treeview, frame: GraphFrame) -> None:
        roots = tree.get_children()
        expanded = {key for key in roots if tree.item(key, "open")}
        selection = tree.selection()
        focus = tree.focus()
        x, y = tree.xview()[0], tree.yview()[0]
        if roots:
            tree.delete(*roots)
        for row in frame.contexts:
            _add_graph_row(tree, "", row, frame, opened=not roots or row.key in expanded)
            for child in row.children:
                _add_graph_row(tree, row.key, child, frame)
        tree.selection_set([key for key in selection if tree.exists(key)])
        if focus and tree.exists(focus):
            tree.focus(focus)
        tree.xview_moveto(x)
        tree.yview_moveto(y)


def _add_graph_row(
    tree: ttk.Treeview, parent: str, row: GraphRow, frame: GraphFrame, *, opened: bool = False,
) -> None:
    value = f"● {row.value}" if row.key in frame.changed_values else row.value
    tree.insert(parent, "end", iid=row.key, text=row.name, values=(value, row.relationship), open=opened)
