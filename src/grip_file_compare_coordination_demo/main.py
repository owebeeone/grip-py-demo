"""Compare and edit two files using generated Qt widgets coordinated by GRIP."""

from argparse import ArgumentParser
from pathlib import Path

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QMainWindow
from grip_core import create_atom_value_tap
from grip_file_compare_demo.model import FileCompareRuntime
from grip_pyrolyze import install_grip_session
from pyrolyze.runtime import AppContextStore, DirectRenderContext, RenderContext, dirtyof, is_direct_mode
from pyrolyze_qt6.native_host import QtRoot, QtUiPoster, _show_attached_window_chrome, create_host

from .model import GUTTER_PORT, PANE_PORT, CoordinationRuntime


class _ConfirmClose(QObject):
    def __init__(self, files: FileCompareRuntime, root: QtRoot) -> None:
        super().__init__()
        self._files = files
        self._root = root

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Close or not isinstance(watched, QMainWindow):
            return False

        from grip_file_compare_demo.controls import confirm_discard

        if watched.isVisible() and not confirm_discard(self._files, ("left", "right")):
            event.ignore()
            return True
        # A queued reconcile shows the mounted window. Retire the root before
        # Qt finishes closing it so pending renders cannot open it again.
        self._root.close()
        return False


def build_app_root(runtime: CoordinationRuntime) -> QtRoot:
    from grip_file_compare_demo.controls import install_file_actions

    from .qt_ports import EditorPort, GutterPort
    from .view import comparison_window

    host = create_host()
    store = AppContextStore(host_app=host.app)
    install_grip_session(store, runtime.grok, main_presentation_context=runtime.context)
    poster = QtUiPoster.instance()
    for side, context in runtime.panes.items():
        context.register_tap(create_atom_value_tap(PANE_PORT, initial=EditorPort(runtime, side, poster)))
    runtime.grok.main_home_context.register_tap(create_atom_value_tap(GUTTER_PORT, initial=GutterPort(runtime)))

    if is_direct_mode():
        def on_root_replaced(replaced: object) -> None:
            if host.root_node is None:
                host.root_node = host.engine._to_widget_node(replaced)
            else:
                host.engine._sync_widget_node(host.root_node, replaced)
            host.root_widget = host.root_node.widget
            if host._shown and host.root_widget is not None:
                host.root_widget.show()
                _show_attached_window_chrome(host.root_widget)

        direct_ctx = DirectRenderContext(
            engine=host.engine._engine,
            app_context_store=store,
            on_root_replaced=on_root_replaced,
        )
        root = QtRoot(host=host, context=direct_ctx, poster=poster)
        direct_ctx.set_flush_poster(root.post_flush)
        try:
            close_guard = _ConfirmClose(runtime.files, root)
            install_file_actions(runtime.files, undo=runtime.undo)
            mounted = direct_ctx.mount(comparison_window, runtime.files, close_guard)
            host.root_node = host.engine._to_widget_node(mounted)
            host.root_widget = host.root_node.widget
        except BaseException:
            root.close()
            raise
        return root

    context = RenderContext(app_context_store=store)
    root = QtRoot(host=host, context=context, poster=poster)
    context.set_flush_poster(root.post_flush)
    try:
        close_guard = _ConfirmClose(runtime.files, root)
        install_file_actions(runtime.files, undo=runtime.undo)
        context.mount(lambda: comparison_window._pyrolyze_meta._func(
            context, dirtyof(), runtime.files, close_guard,
        ))
        root.reconcile()
    except BaseException:
        root.close()
        raise
    return root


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
