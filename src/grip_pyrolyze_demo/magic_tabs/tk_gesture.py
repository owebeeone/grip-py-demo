"""Watch notebook input before the docking adapter consumes it."""

import tkinter as tk
from tkinter import ttk

from pyrolyze.magic_tabs import Floating

from .drag import Drag
from .shared import DemoWorkbench


class TearOff:
    def __init__(self, window: tk.Toplevel, desk: DemoWorkbench) -> None:
        self.window = window
        self.desk = desk
        self.drag: Drag | None = None
        self.tag = f"DemoDrag:{window}"
        window.bind("<Map>", self.attach, add="+")
        window.bind("<Destroy>", self.close, add="+")
        self.bindings = {}
        # A tag local to this window handles future notebooks created by splits.
        for sequence, callback in (
            ("<ButtonPress-1>", self.start), ("<B1-Motion>", self.motion),
            ("<ButtonRelease-1>", self.release), ("<Escape>", self.cancel),
            ("<FocusOut>", self.cancel), ("<Unmap>", self.cancel),
        ):
            self.bindings[sequence] = window.bind_class(self.tag, sequence, callback)

    def close(self, event: tk.Event) -> None:
        if event.widget is self.window:
            root = self.window.nametowidget(".")
            for sequence, command in self.bindings.items():
                self.window.unbind_class(self.tag, sequence)
                root.deletecommand(command)
            self.bindings.clear()

    def attach(self, event: tk.Event) -> None:
        widget = event.widget
        if isinstance(widget, ttk.Notebook) and self.tag not in widget.bindtags():
            widget.bindtags((self.tag, *widget.bindtags()))
            # First configure can precede mapping, when TkDocking skips layout.
            if widget.master.winfo_manager() == "pack":
                widget.master.master.event_generate("<Configure>", when="tail")

    def start(self, event: tk.Event) -> None:
        self.cancel(event)
        widget = event.widget
        try:
            index = widget.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return
        labels = tuple(widget.tab(page, "text") for page in widget.tabs())
        self.drag = Drag.begin(self.desk, labels, index, (event.x_root, event.y_root))

    def outside(self, event: tk.Event) -> bool:
        x, y = event.x_root - self.window.winfo_rootx(), event.y_root - self.window.winfo_rooty()
        return not (0 <= x < self.window.winfo_width() and 0 <= y < self.window.winfo_height())

    def motion(self, event: tk.Event) -> None:
        if self.drag is not None:
            self.drag.move((event.x_root, event.y_root), self.outside(event))

    def cancel(self, _event: tk.Event) -> None:
        self.drag = None

    def release(self, event: tk.Event) -> None:
        drag, self.drag = self.drag, None
        if drag is not None and drag.release(self.desk, self.outside(event)):
            host = next(item for item in self.desk.presentation.floating if item.tab.id == drag.tab_id)
            # Resolve the child created by the render scheduled on release.
            self.window.after_idle(self.place, host, event.x_root, event.y_root)

    def place(self, host: Floating, x: int, y: int) -> None:
        if host not in self.desk.presentation.floating:
            return
        for child in self.window.winfo_children():
            if isinstance(child, tk.Toplevel) and child.title() == host.tab.title:
                def position() -> None:
                    if host not in self.desk.presentation.floating or not child.winfo_exists():
                        return
                    border = child.winfo_rootx() - child.winfo_x()
                    title = child.winfo_rooty() - child.winfo_y()
                    left = x - child.winfo_width() // 2 - border
                    top = y - title // 2
                    # Preserve negative virtual desktop coordinates.
                    child.geometry(f"+{left}+{top}")

                def mapped(event: tk.Event) -> None:
                    if event.widget is child:
                        child.unbind("<Map>", binding)
                        child.after_idle(position)

                # The initial unmapped size can still be 1x1.
                if child.winfo_ismapped():
                    child.after_idle(position)
                else:
                    binding = child.bind("<Map>", mapped, add="+")
                return
