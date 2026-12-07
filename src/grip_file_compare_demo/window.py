#@pyrolyze
"""Ask before closing File Compare with unsaved edits.

PyRolyze's generated ``CQMainWindow`` exposes ordinary window properties and
child layout. ``ComparisonWindow`` overrides Qt's ``closeEvent`` to call the
view's confirmation callback and ignore the close event if the user cancels.
"""

from collections.abc import Callable
from dataclasses import replace

from frozendict import frozendict
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow

from pyrolyze.api import UIElement, call_native, pyrolyze
from pyrolyze.backends.model import AccessorKind, PropMode, UiPropSpec
from pyrolyze_qt6.generated_library import PySide6UiLibrary


class ComparisonWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._confirm_close = None

    def set_confirm_close(self, confirm: Callable[[], bool]) -> None:
        self._confirm_close = confirm

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.isVisible() and self._confirm_close is not None and not self._confirm_close():
            event.ignore()
            return
        super().closeEvent(event)


_WINDOW_KIND = "ComparisonWindow"
_MAIN_WINDOW = PySide6UiLibrary.WIDGET_SPECS["QMainWindow"]
# Reuse the stock window properties and child mounting with a different native
# class. The new confirm_close property calls ComparisonWindow.set_confirm_close.
WINDOW_SPECS = {
    _WINDOW_KIND: replace(
        _MAIN_WINDOW,
        kind=_WINDOW_KIND,
        mounted_type_name=f"{__name__}.ComparisonWindow",
        props=frozendict({
            **_MAIN_WINDOW.props,
            "confirm_close": UiPropSpec(
                "confirm_close", None, PropMode.CREATE_UPDATE,
                setter_kind=AccessorKind.METHOD, setter_name="set_confirm_close",
            ),
        }),
    ),
}


@pyrolyze
def comparison_window(confirm_close: Callable[[], bool]) -> None:
    # call_native emits a UIElement with the custom kind. On mount, the Qt
    # backend looks up that kind and instantiates ComparisonWindow.
    call_native(UIElement)(kind=_WINDOW_KIND, props={
        "windowTitle": "File Compare",
        "minimumWidth": 920,
        "minimumHeight": 500,
        "confirm_close": confirm_close,
    })
