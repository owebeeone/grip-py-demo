"""Check placement using the native parent of each control."""

import sys
from time import monotonic, sleep

import pyrolyze  # noqa: F401 - enable the compiler before importing UI modules


def exercise(runtime, drain, click, regions, source, check_appearance):
    from grip_core.debug.snapshot import GraphModel
    from grip_pyrolyze_demo.panel_theme import OCEAN, PLUM

    def wait(check):
        deadline = monotonic() + 5
        while True:
            drain()
            if check():
                return
            if monotonic() > deadline:
                raise AssertionError(regions())
            sleep(0.01)

    wait(lambda: runtime.get_tab() == "panels" and "Count 0" in regions().get("Header", []))
    code = source("panels")
    assert "advertise_mount" in code and "use_grip" in code
    assert "Ocean theme" in regions()["Body"]
    check_appearance(OCEAN)
    click("Count 0")
    wait(lambda: "Count 1" in regions()["Header"])
    click("Move counter")
    wait(lambda: "Count 1" in regions()["Footer"])
    click("Switch theme")
    wait(lambda: "Plum theme" in regions()["Body"])
    check_appearance(PLUM)
    frame = GraphModel(runtime.grok).refresh()
    assert any("PanelTheme" in row.name for group in frame.contexts for row in group.children)
    assert "Count 1" in regions()["Footer"]
    click("Count 1")
    wait(lambda: "Count 2" in regions()["Footer"])
    click("Move counter")
    wait(lambda: "Count 2" in regions()["Header"])
    assert "Count 2" not in regions()["Footer"]
    click("Switch theme")
    wait(lambda: "Ocean theme" in regions()["Body"])
    check_appearance(OCEAN)
    assert "Count 2" in regions()["Header"]


def qt():
    from PySide6.QtWidgets import QLabel, QPushButton
    from grip_pyrolyze_demo.main import build_app_host
    from grip_pyrolyze_demo.source_view import page_source

    host, ctx, runtime = build_app_host()
    runtime.set_weather_provider("mock")
    root = host.root_widget

    def click(text):
        next(b for b in root.findChildren(QPushButton) if b.text() == text).click()

    def regions():
        return {
            label.text(): [w.text() for w in label.parentWidget().children()
                           if isinstance(w, (QPushButton, QLabel))]
            for label in root.findChildren(QLabel) if label.text() in ("Header", "Body", "Footer")
        }

    def check_appearance(theme):
        for label in root.findChildren(QLabel):
            if label.text() in ("Header", "Body", "Footer"):
                region = getattr(theme, label.text().lower())
                assert region.background in label.parentWidget().styleSheet()
        button = next(b for b in root.findChildren(QPushButton) if b.text() == "Switch theme")
        assert theme.action.background in button.styleSheet()

    try:
        click("Explore Composite Panels")
        exercise(runtime, host.app.processEvents, click, regions, page_source, check_appearance)
    finally:
        host.close()
        ctx.close_app_contexts()


def tk():
    from grip_pyrolyze_tk_demo.main import build_app_host
    from grip_pyrolyze_tk_demo.inspection import _page_source

    host, ctx, runtime = build_app_host()
    runtime.set_weather_provider("mock")

    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)

    def text(widget):
        return str(widget["text"]) if "text" in widget.keys() else ""

    def click(title):
        next(w for w in widgets(host.root) if text(w) == title).invoke()

    def regions():
        return {
            text(w): [text(s) for s in w.master.winfo_children()]
            for w in widgets(host.root) if text(w) in ("Header", "Body", "Footer")
        }

    def check_appearance(theme):
        for widget in widgets(host.root):
            title = text(widget)
            if title in ("Header", "Body", "Footer"):
                assert widget.master.cget("background") == getattr(theme, title.lower()).background
            if title in ("Switch theme", "Move counter") or title.startswith("Count "):
                assert widget.winfo_ismapped() and widget.winfo_width() >= widget.winfo_reqwidth()
                if sys.platform == "darwin":
                    # Aqua gives native ttk buttons a matching face and text color.
                    assert widget.winfo_class() == "TButton"
                else:
                    assert widget.cget("background") == theme.action.background
                    assert widget.cget("foreground") == theme.action.foreground

    try:
        host.show()
        click("Composite Panels")
        exercise(runtime, host.root.update, click, regions, _page_source, check_appearance)
    finally:
        ctx.close_app_contexts()


def appkit():
    from test_grip_pyrolyze_appkit_demo import Scene
    from grip_pyrolyze_appkit_demo.inspection import page_source

    scene = Scene()

    def regions():
        return {
            str(w.stringValue()): [
                str(s.title()) if hasattr(s, "title") else str(s.stringValue())
                for s in w.superview().arrangedSubviews()
            ]
            for w in scene.views("paragraph") if str(w.stringValue()) in ("Header", "Body", "Footer")
        }

    def check_appearance(theme):
        from pyrolyze_appkit.native_kinds import color_hex

        for w in scene.views("paragraph"):
            name = str(w.stringValue())
            if name in ("Header", "Body", "Footer"):
                row = w.superview()
                box = next(b for b in scene.views("box") if b.contentView() == row.superview())
                assert color_hex(box.fillColor()).lower() == getattr(theme, name.lower()).background

    try:
        scene.host.show()
        scene.select_tab("Composite Panels")
        exercise(scene.runtime, scene.drain, scene.click, regions, page_source, check_appearance)
        assert not scene.host.errors
    finally:
        scene.close()


if __name__ == "__main__":
    {"qt": qt, "tk": tk, "appkit": appkit}[sys.argv[1]]()
