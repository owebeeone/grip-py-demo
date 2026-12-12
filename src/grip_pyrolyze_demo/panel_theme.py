"""Two portable theme presets shared by the three native panel examples."""

from grip_core import Grip
from grip_pyrolyze import define_grip
from grip_pyrolyze.appearance import Appearance, Theme


def preset(tint: str, surface: str, accent: str, ink: str, size: int) -> Theme:
    trim = Appearance(tint, ink)
    body = Appearance(surface, ink)
    return Theme(
        header=trim, body=body, footer=trim,
        heading=Appearance(tint, accent, size), text=body, action=Appearance(accent, "#ffffff"),
    )


OCEAN = preset("#d5f0ef", "#effafa", "#007875", "#153847", 16)
PLUM = preset("#efdcfa", "#fbf4ff", "#964e99", "#3e224b", 20)
PANEL_THEME: Grip[Theme] = define_grip("PanelTheme", OCEAN)
