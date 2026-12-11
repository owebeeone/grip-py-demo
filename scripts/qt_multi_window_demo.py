"""Run the Qt multi-window demo with `python scripts/qt_multi_window_demo.py`."""

from pyrolyze_qt6.native_host import QtRoot, mount_root


def build_demo() -> QtRoot:
    from qt_multi_window_view import window_demo

    root = mount_root(window_demo)
    try:
        root.host.show()
    except BaseException:
        root.close()
        raise
    return root


def main() -> int:
    root = build_demo()
    try:
        return root.host.app.exec()
    finally:
        root.close()


if __name__ == "__main__":
    raise SystemExit(main())
