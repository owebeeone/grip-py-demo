"""Extend the native dock's gesture so a single monitor owns press and release."""

import AppKit as AK

from grip_pyrolyze_appkit_demo.stacking import fill_column
from pyrolyze.magic_tabs import Applied
from pyrolyze_appkit.extensions._tab_docking import AppKitDocking


class DemoDocking(AppKitDocking):
    def mount(self, root):
        self._drops = {}
        super().mount(root)
        self.workbench.session.docking = self

    def unmount(self, root):
        if self.workbench.session.docking is self:
            self.workbench.session.docking = None
        super().unmount(root)

    def restore_layout(self):
        # Host reconciliation can reinsert our manual panes into the horizontal
        # stack on every data refresh. Restore their frames before the next draw.
        if self._root is not None and self._root.arrangedSubviews():
            self._layout()
        if self._drops and self._root is not None:
            self._place_floating()

    def _place_floating(self):
        # Reconciliation creates the owned NSWindow and fits its content.
        # Anchor once, using the actual decorated frame in Cocoa screen points.
        window = self._root.window()
        if window is None:
            return
        for host, point in tuple(self._drops.items()):
            if host not in self.workbench.presentation.floating:
                del self._drops[host]
                continue
            for child in window.childWindows() or ():
                if child.title() == host.tab.title:
                    frame = child.frame()
                    title = frame.size.height - child.contentRectForFrameRect_(frame).size.height
                    del self._drops[host]
                    child.setFrameTopLeftPoint_((point.x - frame.size.width / 2, point.y + title / 2))
                    break

    def pane_mounted(self, region, view):
        fill_column(view)
        super().pane_mounted(region, view)

    def strip_mounted(self, region, strip, tabs, activate):
        # Keep the drop target usable when a split leaves less height than
        # the page requests. Otherwise AppKit can flatten it to two points.
        strip.setContentCompressionResistancePriority_forOrientation_(
            999, AK.NSLayoutConstraintOrientationVertical,
        )
        super().strip_mounted(region, strip, tabs, activate)

    def page_mounted(self, region, tab_id, page):
        fill_column(page)
        for child in page.arrangedSubviews():
            if isinstance(child, AK.NSStackView):
                fill_column(child)
        super().page_mounted(region, tab_id, page)

    def _handle(self, event):
        if (event.type() == AK.NSEventTypeLeftMouseUp and self._dragging
                and self._press is not None and self._root is not None):
            drag, strip, _, token = self._press
            window = self._root.window()
            if (window is not None and event.window() is window and strip.window() is window
                    and token is AppKitDocking._latest_press and self.workbench.presentation is drag.arrangement
                    and not AK.NSPointInRect(window.convertPointToScreen_(event.locationInWindow()), window.frame())):
                point = window.convertPointToScreen_(event.locationInWindow())
                self.cancel()
                if isinstance(self.workbench.detach(drag.tab_id), Applied):
                    host = next(item for item in self.workbench.presentation.floating if item.tab.id == drag.tab_id)
                    self._drops[host] = point
                    self._place_floating()
                return True
        return super()._handle(event)
