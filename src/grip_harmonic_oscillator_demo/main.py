"""Run the GRIP-backed PyRolyze harmonic oscillator demo."""

from argparse import ArgumentParser
from collections import ChainMap
from importlib.util import find_spec

from PySide6.QtWidgets import QApplication
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_qt6.engine import PySide6WidgetEngine
from pyrolyze_qt6.generated_library import PySide6UiLibrary
from pyrolyze_qt6.native_host import NativePySide6Host, QtRoot, QtUiPoster

from .model import OscillatorRuntime


def build_app_root(runtime: OscillatorRuntime) -> QtRoot:
    from .view import oscillator
    from .widgets import WIDGET_SPECS

    app = QApplication.instance() or QApplication([])
    specs = ChainMap(WIDGET_SPECS, PySide6UiLibrary.WIDGET_SPECS)
    host = NativePySide6Host(app=app, engine=PySide6WidgetEngine(specs))
    context = RenderContext()
    root = QtRoot(host=host, context=context, poster=QtUiPoster.instance())
    context.set_flush_poster(root.post_flush)
    try:
        context.mount(lambda: oscillator._pyrolyze_meta._func(context, dirtyof(), runtime))
        root.reconcile()
    except BaseException:
        root.close()
        raise
    return root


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
