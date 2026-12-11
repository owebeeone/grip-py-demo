#@pyrolyze
"""A PyRolyze root with independent Qt windows and an owned window."""

from functools import partial

from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QWidget

from pyrolyze.api import keyed, mount, pyrolyze, use_state
from pyrolyze.windows import Window, WindowRoot, child_windows
from pyrolyze_qt6.generated_library import PySide6UiLibrary as W

WINDOW_WIDTH = 300
WINDOW_HEIGHT = 150


def place_window(number: int, widget: QWidget) -> None:
    screen = QGuiApplication.screenAt(QCursor.pos()) or widget.screen()
    area = screen.availableGeometry()
    step_x, step_y = WINDOW_WIDTH + 24, WINDOW_HEIGHT + 48
    columns = max(1, area.width() // step_x)
    rows = max(1, area.height() // step_y)
    row, column = divmod((number - 1) % (columns * rows), columns)
    widget.move(area.x() + 12 + column * step_x, area.y() + 36 + row * step_y)


@pyrolyze
def window_demo() -> None:
    state, set_state = use_state((4, (2, 3)))
    _, open_windows = state
    main_open, set_main_open = use_state(True)
    owned_open, set_owned_open = use_state(False)
    close_requested, set_close_requested = use_state(False)

    def open_window() -> None:
        set_state(lambda current: (current[0] + 1, (*current[1], current[0])))

    def close_window(number: int) -> None:
        set_state(lambda current: (current[0], tuple(item for item in current[1] if item != number)))

    def dismiss_confirmation() -> None:
        set_close_requested(False)

    with WindowRoot():
        if main_open:
            with Window(
                "Qt Window Demo", width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
                on_mount=partial(place_window, 1),
                on_close_requested=lambda: set_close_requested(True),
            ):
                with W.CQWidget():
                    with W.CQVBoxLayout():
                        W.CQLabel(f"{len(open_windows) + 1} independent windows")
                        W.CQPushButton("Open Window", on_clicked=open_window)
                        W.CQPushButton(
                            "Open Owned Window", enabled=not owned_open,
                            on_clicked=lambda: set_owned_open(True),
                        )
                with mount(child_windows):
                    if owned_open:
                        with Window(
                            "Owned Window", width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
                            on_close_requested=lambda: set_owned_open(False),
                        ):
                            W.CQLabel("Owned by Qt Window Demo")
                    if close_requested:
                        with Window(
                            "Close Qt Window Demo?", width=350, height=120,
                            on_close_requested=dismiss_confirmation,
                        ):
                            with W.CQWidget():
                                with W.CQVBoxLayout():
                                    W.CQLabel("Independent windows will stay open.")
                                    with W.CQHBoxLayout():
                                        W.CQPushButton(
                                            "Cancel", on_clicked=dismiss_confirmation,
                                        )
                                        W.CQPushButton(
                                            "Close Main Window", on_clicked=lambda: set_main_open(False),
                                        )
        for number in keyed(open_windows, key=int):
            with Window(
                f"Qt Window {number}", width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
                on_mount=partial(place_window, number),
                on_close_requested=partial(close_window, number),
            ):
                W.CQLabel("Independent window")
