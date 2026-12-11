"""Compare and edit two files using generated Qt widgets coordinated by GRIP."""

from argparse import ArgumentParser
from pathlib import Path

from grip_core import create_atom_value_tap
from grip_pyrolyze import install_grip_session
from pyrolyze.runtime import AppContextStore
from pyrolyze_qt6.native_host import QtRoot, QtUiPoster, create_host, mount_root

from .model import GUTTER_PORT, PANE_PORT, CoordinationRuntime


def build_app_root(runtime: CoordinationRuntime) -> QtRoot:
    from grip_file_compare_demo.controls import install_file_actions

    from .qt_ports import EditorPort, GutterPort
    from .view import comparison_window

    host = create_host()

    def configure_store(store: AppContextStore) -> None:
        install_grip_session(store, runtime.grok, main_presentation_context=runtime.context)
        poster = QtUiPoster.instance()
        for side, context in runtime.panes.items():
            context.register_tap(create_atom_value_tap(PANE_PORT, initial=EditorPort(runtime, side, poster)))
        runtime.grok.main_home_context.register_tap(create_atom_value_tap(GUTTER_PORT, initial=GutterPort(runtime)))

    install_file_actions(runtime.files, undo=runtime.undo)
    return mount_root(comparison_window, runtime.files, host=host, configure_store=configure_store)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="FILE", help="two UTF-8 files to compare")
    args = parser.parse_args()
    if args.files and len(args.files) != 2:
        parser.error("provide two files or omit the paths to open the sample comparison")

    paths = (args.files[0], args.files[1]) if args.files else None
    try:
        runtime = CoordinationRuntime(paths)
    except (OSError, ValueError) as error:
        parser.error(str(error))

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
