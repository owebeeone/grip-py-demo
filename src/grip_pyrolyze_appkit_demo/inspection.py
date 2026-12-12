"""Toolkit-neutral inspector data for the AppKit demo: graph text and example source.

The Qt inspector embeds a ``GripGraphView`` tree and the Tk demo fills a ``Treeview``.
The AppKit catalog has no outline or table kind, so the live graph is rendered
as indented text in a read-only ``code_view``. ``GraphModel`` (from
``grip_core.debug.snapshot``) supplies the same rows and change markers the Tk
inspector shows.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from grip_core.debug.snapshot import GraphFrame, GraphModel, GraphRow
from grip_pyrolyze_demo.demo_runtime import DemoRuntime
from grip_pyrolyze_demo.grips import TabName
from grip_pyrolyze_demo.source_view import panel_source, _PROVIDERS, _source


_PACKAGE = "grip_pyrolyze_appkit_demo"
_UI_FUNCTIONS: dict[str, tuple[str, ...]] = {
    "overview": ("overview_panel", "guide_card", "tab_bar"),
    "clock": ("clock_panel", "clock_value", "count_editor", "description_editor"),
    "calc": ("calculator_panel",),
    "weather": ("weather_panel", "weather_column"),
    "coins": ("coin_panel", "coin_column", "_coin_price"),
}
_QT_EDITORS = ("grip_pyrolyze_demo", "editors.py")


def page_source(tab: TabName) -> str:
    """The AppKit authoring source for ``tab`` followed by its shared providers."""
    if tab == "panels":
        return panel_source(__package__)
    sources: list[tuple[str, str, tuple[str, ...]]] = [(_PACKAGE, "ui.py", _UI_FUNCTIONS[tab])]
    if tab == "clock":
        sources.append((_PACKAGE, "editors.py", ()))
    sources.extend(entry for entry in _PROVIDERS[tab] if entry[:2] != _QT_EDITORS)
    return "\n\n".join(
        f"# {package.replace('.', '/')}/{name}\n{_source(package, name, definitions)}"
        for package, name, definitions in sources
    )


def graph_text(frame: GraphFrame) -> str:
    lines: list[str] = []

    def add(row: GraphRow, depth: int) -> None:
        marker = "* " if row.key in frame.changed_values else "  "
        indent = "    " * depth
        lines.append(f"{marker}{indent}{row.name}")
        lines.append(f"  {indent}    value: {row.value}")
        lines.append(f"  {indent}    {row.relationship}")

    for context in frame.contexts:
        add(context, 0)
        for child in context.children:
            add(child, 1)
    return "\n".join(lines)


def graph_summary(frame: GraphFrame) -> str:
    summary = frame.snapshot.summary
    return (
        f"{summary.live_context_count} contexts · {summary.tap_count} providers · "
        f"{summary.drip_count} consumers · {len(frame.changed_values)} changed (marked *)"
    )


def _choose_save_path() -> str | None:
    import AppKit

    panel = AppKit.NSSavePanel.savePanel()
    panel.setTitle_("Dump Graph")
    panel.setNameFieldStringValue_("grip-graph.json")
    if panel.runModal() != AppKit.NSModalResponseOK:
        return None
    url = panel.URL()
    return None if url is None else str(url.path())


def _show_warning(title: str, message: str) -> None:
    import AppKit

    alert = AppKit.NSAlert.alloc().init()
    alert.setMessageText_(title)
    alert.setInformativeText_(message)
    alert.runModal()


@dataclass(eq=False)
class InspectorServices:
    """What the authored inspector needs from the host; tests replace the dialogs."""

    runtime: DemoRuntime
    choose_save_path: Callable[[], str | None] = _choose_save_path
    show_warning: Callable[[str, str], None] = _show_warning
    refresh_seconds: float = 0.7
    model: GraphModel = field(init=False)

    def __post_init__(self) -> None:
        self.model = GraphModel(self.runtime.grok)

    def refresh_for(self, revision: int) -> GraphFrame:
        """A fresh graph frame; ``revision`` only ties the call to the render that asked."""
        del revision
        return self.model.refresh()

    def dump_graph(self) -> Path | None:
        path = self.choose_save_path()
        if not path:
            return None
        try:
            GraphModel(self.runtime.grok).refresh().write_json(Path(path))
        except (OSError, ValueError) as error:
            self.show_warning("Graph could not be saved", str(error))
            return None
        return Path(path)
