#@pyrolyze
"""Qt rows for the shared panel."""

from collections.abc import Callable

from grip_pyrolyze.appearance import Appearance
from pyrolyze.api import advertise_mount, default, pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt

from .panels import PanelWidgets


def style(look: Appearance) -> str:
    return (f"background-color: {look.background}; color: {look.foreground}; "
            f"font-size: {look.text_pt}pt; padding: 6px; border-radius: 4px;")


@pyrolyze
def panel_region(name: str, surface: Appearance, heading: Appearance) -> None:
    with Qt.CQWidget(objectName=name, styleSheet=f"#{name} {{ background-color: {surface.background}; }}"):
        with Qt.CQHBoxLayout():
            Qt.CQLabel(name, styleSheet=style(heading) + "font-weight: bold;")
            advertise_mount("contents", target=default, expose=True)


@pyrolyze
def panel_label(text: str, look: Appearance) -> None:
    Qt.CQLabel(text, styleSheet=style(look))


@pyrolyze
def panel_button(text: str, look: Appearance, command: Callable[[], None]) -> None:
    Qt.CQPushButton(text, styleSheet=style(look), on_clicked=command)


PANEL_WIDGETS = PanelWidgets(panel_region, panel_label, panel_button)
