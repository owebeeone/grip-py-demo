#@pyrolyze
"""Tk rows for the shared panel."""

from collections.abc import Callable
import sys

from grip_pyrolyze.appearance import Appearance
from grip_pyrolyze_demo.panels import PanelWidgets
from pyrolyze.api import advertise_mount, mount, pyrolyze
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


@pyrolyze
def panel_region(name: str, surface: Appearance, heading: Appearance) -> None:
    with Tk.CFrame(background=surface.background, padx=10, pady=8):
        with mount(Tk.mounts.pack(side="left", padx=6)):
            Tk.CLabel(text=name, background=surface.background, foreground=heading.foreground,
                      font=("TkDefaultFont", heading.text_pt, "bold"))
        advertise_mount("contents", target=Tk.mounts.pack(side="left", padx=6), expose=True)


@pyrolyze
def panel_label(text: str, look: Appearance) -> None:
    Tk.CLabel(text=text, background=look.background, foreground=look.foreground,
              font=("TkDefaultFont", look.text_pt))


@pyrolyze
def panel_button(text: str, look: Appearance, command: Callable[[], None]) -> None:
    # Aqua paints its own button face even when Tk accepts a background color.
    if sys.platform == "darwin":
        Tk.CTtkButton(text=text, on_command=command)
    else:
        Tk.CButton(text=text, background=look.background, foreground=look.foreground,
                   font=("TkDefaultFont", look.text_pt), on_command=command)


PANEL_WIDGETS = PanelWidgets(panel_region, panel_label, panel_button)
