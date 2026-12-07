"""Run the GRIP-backed PyRolyze financial charts demo."""

from argparse import ArgumentParser
from collections import ChainMap
from importlib.util import find_spec

from PySide6.QtWidgets import QApplication
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_qt6.engine import PySide6WidgetEngine
from pyrolyze_qt6.generated_library import PySide6UiLibrary
from pyrolyze_qt6.native_host import NativePySide6Host, QtRoot, QtUiPoster

from .history import sample_history, yahoo_history
from .model import ChartRuntime


def build_app_root(runtime: ChartRuntime, source_label: str) -> QtRoot:
    from .view import financial_charts
    from .widgets import WIDGET_SPECS

    app = QApplication.instance() or QApplication([])
    specs = ChainMap(WIDGET_SPECS, PySide6UiLibrary.WIDGET_SPECS)
    host = NativePySide6Host(app=app, engine=PySide6WidgetEngine(specs))
    context = RenderContext()
    root = QtRoot(host=host, context=context, poster=QtUiPoster.instance())
    context.set_flush_poster(root.post_flush)
    try:
        context.mount(
            lambda: financial_charts._pyrolyze_meta._func(context, dirtyof(), runtime, source_label)
        )
        root.reconcile()
    except BaseException:
        root.close()
        raise
    return root


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="load one year of daily bars from Yahoo Finance")
    args = parser.parse_args()
    if find_spec("pyqtgraph") is None:
        parser.error("install the financial-charts extra to run this example")
    if args.live and find_spec("yfinance") is None:
        parser.error("--live requires the yahoo-finance extra")

    source = yahoo_history if args.live else sample_history
    label = "Yahoo Finance · one year of daily bars" if args.live else "Simulated data · enter any ticker"
    runtime = ChartRuntime(source)
    try:
        root = build_app_root(runtime, label)
        try:
            return root.host.exec()
        finally:
            root.close()
    finally:
        runtime.close()


if __name__ == "__main__":
    raise SystemExit(main())
