"""Run the GRIP-backed PyRolyze harmonic oscillator demo."""

from argparse import ArgumentParser
from collections import ChainMap
from importlib.util import find_spec

from PySide6.QtWidgets import QApplication
from pyrolyze_qt6.engine import PySide6WidgetEngine
from pyrolyze_qt6.generated_library import PySide6UiLibrary
from pyrolyze_qt6.native_host import NativePySide6Host, QtRoot, mount_root

from .model import OscillatorRuntime


def build_app_root(runtime: OscillatorRuntime) -> QtRoot:
    from .view import oscillator
    from .widgets import WIDGET_SPECS

    app = QApplication.instance() or QApplication([])
    specs = ChainMap(WIDGET_SPECS, PySide6UiLibrary.WIDGET_SPECS)
    host = NativePySide6Host(app=app, engine=PySide6WidgetEngine(specs))
    return mount_root(oscillator, runtime, host=host)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.parse_args()
    if find_spec("pyqtgraph") is None:
        parser.error("install the harmonic-oscillator extra to run this example")

    runtime = OscillatorRuntime()
    try:
        root = build_app_root(runtime)
        try:
            return root.host.exec()
        finally:
            root.close()
    finally:
        runtime.close()


if __name__ == "__main__":
    raise SystemExit(main())
