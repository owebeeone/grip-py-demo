import argparse

from pyrolyze_graph import graph_view


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=("qt6", "tk", "appkit"))
    parser.add_argument("--layout", choices=("hierarchy", "force"), default="force")
    parser.add_argument("--smoke-seconds", type=float)
    args = parser.parse_args()
    from pyrolyze.desktop import load_desktop_backend

    from .view import app

    backend = load_desktop_backend(args.backend)
    view = graph_view(args.backend)

    if args.backend == "appkit":
        import AppKit
        from PyObjCTools import AppHelper

        native = AppKit.NSApplication.sharedApplication()
        native.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)

    def stop():
        if args.backend == "qt6":
            root.host.app.exit()
        elif args.backend == "tk":
            root.host.root.quit()
        else:
            AppHelper.stopEventLoop()

    root = backend.mount_root(
        app, view, args.layout, stop, not backend.reduced_motion()
    )
    try:
        seconds = args.smoke_seconds
        if args.backend == "qt6":
            from PySide6.QtCore import QTimer

            if seconds:
                QTimer.singleShot(round(seconds * 1000), stop)
            return root.host.exec()
        if args.backend == "tk":
            if seconds:
                root.host.root.after(round(seconds * 1000), stop)
            return root.host.run()
        root.show()
        native.activateIgnoringOtherApps_(True)
        if seconds:
            AppHelper.callLater(seconds, stop)
        AppHelper.runEventLoop(installInterrupt=True)
    finally:
        root.close()


if __name__ == "__main__":
    raise SystemExit(main())
