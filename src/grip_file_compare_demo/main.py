"""Run the GRIP-backed PyRolyze file comparison demo."""

from argparse import ArgumentParser
from collections import ChainMap
from pathlib import Path

from PySide6.QtWidgets import QApplication
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_qt6.engine import PySide6WidgetEngine
from pyrolyze_qt6.generated_library import PySide6UiLibrary
from pyrolyze_qt6.native_host import NativePySide6Host, QtRoot, QtUiPoster

from .model import FileCompareRuntime


def build_app_root(runtime: FileCompareRuntime) -> QtRoot:
    from .view import file_compare
    from .widgets import WIDGET_SPECS
    from .window import WINDOW_SPECS

    app = QApplication.instance() or QApplication([])
    specs = ChainMap(WINDOW_SPECS, WIDGET_SPECS, PySide6UiLibrary.WIDGET_SPECS)
    host = NativePySide6Host(app=app, engine=PySide6WidgetEngine(specs))
    context = RenderContext()
    root = QtRoot(host=host, context=context, poster=QtUiPoster.instance())
    context.set_flush_poster(root.post_flush)
    try:
        context.mount(lambda: file_compare._pyrolyze_meta._func(context, dirtyof(), runtime))
        root.reconcile()
    except BaseException:
        root.close()
        raise
    return root


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="FILE", help="two files to compare")
    args = parser.parse_args()
    if args.files and len(args.files) != 2:
        parser.error("provide two files or omit the paths to open the sample comparison")

    runtime = FileCompareRuntime()
    try:
        if args.files:
            try:
                runtime.load("left", args.files[0])
                runtime.load("right", args.files[1])
            except (OSError, ValueError) as error:
                parser.error(str(error))

        root = build_app_root(runtime)
        try:
            return root.host.exec()
        finally:
            root.close()
    finally:
        runtime.close()


if __name__ == "__main__":
    raise SystemExit(main())
