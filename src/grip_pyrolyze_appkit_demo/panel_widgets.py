#@pyrolyze
"""AppKit keeps native button styling and maps theme sizes to text styles."""

from collections.abc import Callable

import AppKit
from grip_pyrolyze.appearance import Appearance
from grip_pyrolyze_demo.panels import PanelWidgets
from pyrolyze.api import advertise_mount, default, pyrolyze, use_effect, use_memo
from pyrolyze_appkit.generated_library import AppKitUiLibrary as AK
from pyrolyze_appkit.native_kinds import parse_color

from .stacking import fill_row, loose


class PanelSurface:
    """Keep the native box in sync with the committed theme."""

    def __init__(self) -> None:
        self.box = None
        self.background = None

    def attach(self, box: AppKit.NSBox) -> None:
        self.box = box
        loose(box)
        box.setBoxType_(AppKit.NSBoxCustom)
        box.setBorderWidth_(0.0)
        box.setCornerRadius_(6.0)
        box.setContentViewMargins_((14.0, 4.0))
        # Transactional effects can run before AppKit delivers on_mount.
        if self.background is not None:
            self.paint(self.background)

    def detach(self, box: AppKit.NSBox) -> None:
        if self.box is box:
            self.box = None

    def paint(self, background: str) -> None:
        self.background = background
        if self.box is not None:
            self.box.setFillColor_(parse_color(background))
            self.box.setNeedsDisplay_(True)


@pyrolyze
def panel_region(name: str, surface: Appearance, heading: Appearance) -> None:
    native = use_memo(PanelSurface, deps=())
    use_effect(lambda: native.paint(surface.background), deps=(surface.background,))
    with AK.box(min_height=56.0, on_mount=native.attach, on_unmount=native.detach):
        with AK.row(spacing=16, on_mount=fill_row, min_height=48.0):
            AK.paragraph(value=name, color=heading.foreground,
                         style="title" if heading.text_pt >= 18 else "headline")
            advertise_mount("contents", target=default, expose=True)


@pyrolyze
def panel_label(text: str, look: Appearance) -> None:
    AK.paragraph(value=text, color=look.foreground)


@pyrolyze
def panel_button(text: str, look: Appearance, command: Callable[[], None]) -> None:
    AK.button(title=text, on_click=command)


PANEL_WIDGETS = PanelWidgets(panel_region, panel_label, panel_button)
