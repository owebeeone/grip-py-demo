#@pyrolyze
"""The panel owns placement. Its caller supplies content at stable call sites."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from grip_pyrolyze import use_grip
from pyrolyze.api import ComponentRef, advertise_mount, mount, mount_key, pyrolyze, use_state

from .demo_runtime import DemoRuntime
from .panel_host import PANELS_AVAILABLE

if PANELS_AVAILABLE:
    from grip_pyrolyze.appearance import Appearance, Theme
    from .panel_theme import OCEAN, PANEL_THEME, PLUM


@dataclass(frozen=True)
class PanelWidgets:
    region: ComponentRef[[str, Appearance, Appearance]]
    label: ComponentRef[[str, Appearance]]
    button: ComponentRef[[str, Appearance, Callable[[], None]]]


@pyrolyze
def panel(widgets: PanelWidgets, theme: Theme, at_top: bool) -> None:
    region: ComponentRef[[str, Appearance, Appearance]] = widgets.region
    with region("Header", theme.header, theme.heading):
        if at_top:
            advertise_mount("tools", target=mount_key("contents"), expose=True)
    with region("Body", theme.body, theme.text):
        advertise_mount("body", target=mount_key("contents"), expose=True, default=True)
    with region("Footer", theme.footer, theme.heading):
        if not at_top:
            advertise_mount("tools", target=mount_key("contents"), expose=True)


@pyrolyze
def counter(widgets: PanelWidgets, appearance: Appearance) -> None:
    count, set_count = use_state(0)
    button: ComponentRef[[str, Appearance, Callable[[], None]]] = widgets.button
    button(f"Count {count}", appearance, lambda: set_count(count + 1))


@pyrolyze
def composite_panels(runtime: DemoRuntime, widgets: PanelWidgets) -> None:
    theme = use_grip(PANEL_THEME, runtime.main_context)
    at_top, set_at_top = use_state(True)
    label: ComponentRef[[str, Appearance]] = widgets.label
    button: ComponentRef[[str, Appearance, Callable[[], None]]] = widgets.button
    with panel(widgets, theme, at_top):
        label("Ocean theme" if theme == OCEAN else "Plum theme", theme.text)
        button("Move counter", theme.action, lambda: set_at_top(not at_top))
        button("Switch theme", theme.action, lambda: runtime.panel_theme_tap.set(PLUM if theme == OCEAN else OCEAN))
        with mount(mount_key("tools")):
            counter(widgets, theme.action)
