"""Reproduce the inspector split using the real GRIP pages and native pane sizes."""

from dataclasses import replace
from importlib import import_module
import sys

from pyrolyze.magic_tabs import Applied


def qt(root):
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QPushButton, QTabWidget, QWidget

    root.host.show()

    def drain():
        for _ in range(12):
            QApplication.processEvents()

    def tools():
        return root.windows[0].findChild(QTabWidget, "tools")

    def drag(bar, start, end):
        left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        for kind, point, button, held in (
            (QEvent.Type.MouseButtonPress, start, left, left),
            (QEvent.Type.MouseMove, end, none, left),
            (QEvent.Type.MouseButtonRelease, end, left, none),
        ):
            event = QMouseEvent(kind, QPointF(bar.mapFromGlobal(point)), QPointF(point),
                                button, held, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(bar, event)
            drain()

    def tear_off():
        bar = tools().tabBar()
        end = bar.window().frameGeometry().topRight() + QPoint(80, 150)
        drag(bar, bar.mapToGlobal(bar.tabRect(0).center()), end)
        drain()
        child, = (w for w in QApplication.topLevelWidgets() if w.isVisible() and w.windowTitle() == "Live Graph")
        frame = child.frameGeometry()
        title = child.geometry().top() - frame.top()
        actual = frame.center().x(), frame.top() + title // 2
        assert abs(actual[0] - end.x()) <= 1 and abs(actual[1] - end.y()) <= 1, (actual, end, frame)

    def resize():
        handle = next(w for w in root.windows[0].findChildren(QWidget, "magic-tabs-splitter") if w.width() < w.height())
        start = handle.mapToGlobal(handle.rect().center())
        drag(handle, start, start + QPoint(65, 0))

    def reset():
        window = root.windows[0]
        window.move(55, 73)
        drain()
        geometry = window.geometry()
        window.findChild(QPushButton, "tabs:reset").click()
        drain()
        assert root.windows[0] is window and window.geometry() == geometry

    return drain, lambda: tools().width(), tear_off, reset, resize


def tk_descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from tk_descendants(child)


def tk(root):
    import tkinter as tk
    from tkinter import ttk

    root.host.show()

    def drain():
        for _ in range(6):
            root.host.root.update()

    def tools():
        return next(w for w in tk_descendants(root.windows[0]) if isinstance(w, ttk.Notebook)
                    and w.tabs() and w.tab(0, "text") == "Live Graph")

    def tear_off():
        bar = tools()
        for x in range(0, bar.winfo_width(), 4):
            try:
                if bar.index(f"@{x},10") == 0:
                    break
            except tk.TclError:
                continue
        else:
            raise AssertionError("Live Graph tab missing")
        window = root.windows[0]
        point = window.winfo_rootx() + window.winfo_width() // 2, window.winfo_y() - 60
        dx, dy = point[0] - bar.winfo_rootx(), point[1] - bar.winfo_rooty()
        bar.event_generate("<ButtonPress-1>", x=x, y=10)
        bar.event_generate("<B1-Motion>", x=dx, y=dy, state=256)
        bar.event_generate("<ButtonRelease-1>", x=dx, y=dy)
        drain()
        child, = (w for w in root.windows[0].winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Live Graph")
        actual = child.winfo_rootx() + child.winfo_width() // 2, (child.winfo_y() + child.winfo_rooty()) // 2
        assert all(abs(a - b) <= 1 for a, b in zip(actual, point)), (actual, point, child.geometry())

    def resize():
        handle = next(w for w in tk_descendants(root.windows[0]) if w.winfo_class() == "MagicTabsSplitter"
                      and w.winfo_width() < w.winfo_height())
        start = handle.winfo_rootx() + 2
        for kind, offset in (("<ButtonPress-1>", 0), ("<B1-Motion>", 65), ("<ButtonRelease-1>", 65)):
            handle.event_generate(kind, x=start + offset - handle.winfo_rootx(), y=24)
            drain()

    def reset():
        window = root.windows[0]
        window.geometry("+55+73")
        drain()
        geometry = window.winfo_geometry()
        next(w for w in tk_descendants(window) if isinstance(w, ttk.Button)
             and w.cget("text") == "Reset tabs").invoke()
        drain()
        assert root.windows[0] is window and window.winfo_geometry() == geometry

    return drain, lambda: tools().winfo_width(), tear_off, reset, resize


def appkit(root):
    import AppKit as ak
    from Foundation import NSDate, NSRunLoop

    root.show()

    def drain():
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.13))

    def descendants(widget):
        for child in widget.subviews():
            yield child
            yield from descendants(child)

    def strip(title):
        return next(w for w in descendants(root.windows[0].contentView())
                    if isinstance(w, ak.NSSegmentedControl) and w.labelForSegment_(0) == title)

    def drag(bar, index, end):
        window = root.windows[0]
        group, = bar.accessibilityChildren()
        rect = group.accessibilityChildren()[index].accessibilityFrame()
        start = window.convertPointFromScreen_((rect.origin.x + rect.size.width / 2, rect.origin.y + rect.size.height / 2))
        drag_points(start, end)

    def resize():
        handle = next(w for w in descendants(root.windows[0].contentView())
                      if w.identifier() == "magic-tabs-splitter" and w.frame().size.width < w.frame().size.height)
        start = handle.convertPoint_toView_((2, 22), None)
        drag_points(start, (start.x + 65, start.y))

    def drag_points(start, end):
        window = root.windows[0]
        for kind, point in ((ak.NSEventTypeLeftMouseDown, start), (ak.NSEventTypeLeftMouseDragged, end),
                            (ak.NSEventTypeLeftMouseUp, end)):
            event = ak.NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
                kind, point, 0, 0.0, window.windowNumber(), None, 1, 1, 1.0,
            )
            ak.NSApplication.sharedApplication().sendEvent_(event)
            if kind == ak.NSEventTypeLeftMouseDragged:
                window.displayIfNeeded()
                drain()

    def tear_off():
        window = root.windows[0]
        end = (window.frame().size.width + 80, window.frame().size.height - 150)
        point = window.convertPointToScreen_(end)
        drag(strip("Live Graph"), 0, end)
        drain()
        child, = window.childWindows()
        frame = child.frame()
        title = frame.size.height - child.contentRectForFrameRect_(frame).size.height
        actual = (frame.origin.x + frame.size.width / 2, frame.origin.y + frame.size.height - title / 2)
        assert abs(actual[0] - point.x) <= 1 and abs(actual[1] - point.y) <= 1, (actual, point, frame)

    def split_below():
        bar = strip("Overview")
        pane = bar.superview()
        assert pane.frame().size.height > 300
        target = pane.convertPoint_toView_((pane.bounds().size.width / 2, 8), None)
        index = next(i for i in range(bar.segmentCount()) if bar.labelForSegment_(i) == "Calculator")
        drag(bar, index, target)

    def check_below():
        upper = strip("Overview").superview().frame()
        lower = strip("Calculator").superview().frame()
        assert upper.origin.x == lower.origin.x and upper.size.width == lower.size.width
        assert upper.origin.y >= lower.origin.y + lower.size.height > 0

    def join():
        target = strip("Overview")
        assert target.bounds().size.height >= 20
        point = target.convertPoint_toView_((target.bounds().size.width / 2, 10), None)
        drag(strip("Calculator"), 0, point)

    def reset():
        window = root.windows[0]
        window.setFrameOrigin_((55, 73))
        drain()
        geometry = window.frame()
        next(w for w in descendants(window.contentView()) if isinstance(w, ak.NSButton)
             and w.title() == "Reset tabs").performClick_(None)
        drain()
        assert root.windows[0] is window and window.frame() == geometry

    return drain, lambda: strip("Live Graph").superview().frame().size.width, tear_off, reset, resize, split_below, check_below, join


def exercise(session, drain, width, tear_off, reset, resize, split_below=None, check_below=None, join=None):
    drain()
    desk = session.desk
    original = desk.presentation
    if split_below:
        split_below()
    else:
        assert isinstance(desk.split(desk.ids["calc"], region="examples", edge="below"), Applied)
    drain()
    if check_below:
        check_below()
    baseline = desk.presentation.docking_layout
    full = width()
    assert full > 0
    # A stale split can cause an unwanted responsive switch after a few moves.
    for _ in range(4):
        assert isinstance(desk.split(desk.ids["panels"], region="tools", edge="left"), Applied)
        drain()
        assert 0 < width() < full * 0.6
        assert isinstance(desk.move(desk.ids["panels"], region="examples"), Applied)
        drain()
        assert desk.presentation.docking_layout == baseline
        session.runtime.tick()
        drain()
        assert width() == full, (width(), full)
        if check_below:
            check_below()
        assert session.runtime.get_tab() == "panels"

    assert isinstance(desk.detach(desk.ids["calc"]), Applied)
    drain()
    assert desk.presentation.docking_layout == original.docking_layout
    host, = desk.presentation.floating
    assert isinstance(desk.request_window_close(host), Applied)
    drain()
    assert desk.presentation.docking_layout == baseline
    resize()
    drain()
    session.runtime.tick()
    drain()
    assert width() == full - 65, (width(), full)
    session.runtime.increment_count()
    tear_off()
    drain()
    graph, = desk.presentation.floating
    assert graph.tab.title == "Live Graph"
    reset()
    drain()
    assert replace(session.desk.presentation, revision=original.revision) == original
    assert session.runtime.get_count() == 2
    assert width() == full
    if join:
        # Removing the selected tab reveals Weather. Its height request must
        # not squeeze away the target strip when Calculator returns.
        session.desk.navigate("calc")
        drain()
        split_below()
        drain()
        check_below()
        join()
        drain()
        assert session.desk.presentation.docking_layout == original.docking_layout
        assert session.desk.presentation.active == session.desk.ids["calc"]


def compact_tk(root, session, drain):
    import tkinter as tk
    from tkinter import ttk

    def click(widget, y):
        for event in ("<Enter>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            widget.event_generate(event, x=10, y=y)
            drain()

    window, = root.windows
    window.geometry("477x700")
    drain()
    button, = (w for w in tk_descendants(window) if isinstance(w, ttk.Button)
               and w.winfo_viewable() and w.cget("text").startswith("Tabs (8)"))
    click(button, 10)
    session.runtime.tick()
    drain()
    choices, = (w for w in tk_descendants(window) if isinstance(w, tk.Listbox) and w.winfo_viewable())
    assert choices.size() == 8
    index = next(i for i in range(8) if "Example Source" in choices.get(i))
    _, y, _, height = choices.bbox(index)
    click(choices, y + height // 2)
    assert not choices.winfo_ismapped()
    state = session.desk.presentation
    assert state.active == state.regions[0].tabs[index].id


def compact_qt(root, session, drain):
    from PySide6.QtWidgets import QMenu, QTabWidget, QToolButton

    window, = root.windows
    window.resize(477, window.height())
    drain()
    assert window.width() == 477, window.minimumSize()
    pane, = window.findChildren(QTabWidget)
    chooser = pane.findChild(QToolButton, "magic-tabs-chooser")
    assert pane.count() == 8 and chooser.isVisible()
    assert window.rect().contains(chooser.mapTo(window, chooser.rect().topRight()))
    chooser.click()
    drain()
    menu = pane.findChild(QMenu, "magic-tabs-choices")
    assert menu.isVisible() and len(menu.actions()) == 8
    menu.close()
    session.reset()
    drain()
    assert window.width() == 477


def main(backend):
    module = import_module(f"grip_pyrolyze_demo.magic_tabs.{backend}")
    name, controls = {"qt": ("Qt", qt), "tk": ("Tk", tk), "appkit": ("AppKit", appkit)}[backend]
    session = getattr(module, name + "Session")(
        name, module.ui, module.page, module.graph_page, module.source_page, mock=True, initial="weather",
    )
    errors = []
    options = {}
    if backend == "appkit":
        options["post"] = session.post
        options["report_error"] = errors.append
    try:
        root = module.mount_root(module.app, session, module.surface, configure_store=session.configure, **options)
        try:
            if backend == "tk":
                root.host.root.report_callback_exception = lambda _, exc, tb: errors.append(exc)
            actions = controls(root)
            exercise(session, *actions)
            if backend == "qt":
                compact_qt(root, session, actions[0])
            elif backend == "tk":
                compact_tk(root, session, actions[0])
        finally:
            root.close()
    finally:
        session.runtime.close()
    assert not errors, errors


if __name__ == "__main__":
    main(sys.argv[1])
