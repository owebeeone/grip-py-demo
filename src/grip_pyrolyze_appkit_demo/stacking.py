"""Native stack-view tuning that the AppKit catalog leaves to ``on_mount``.

The catalog's ``row`` and ``column`` have no alignment, distribution or inset
props. ``NSStackView`` pulls its arranged views towards its cross-axis edges
with its own hugging priority, so a column fills its width when that priority
is higher than its children's content hugging. Rows use the ``Fill``
distribution so ``stretch`` weights share the free space.
"""

from __future__ import annotations

import AppKit

_HORIZONTAL = AppKit.NSLayoutConstraintOrientationHorizontal
_VERTICAL = AppKit.NSLayoutConstraintOrientationVertical
_LOOSE = 1.0
# Strong enough to stretch children that hug their content (250), weak enough
# that the window can still be resized by dragging (510) and stays put (500).
_HOLD_EDGES = 490.0


def loose(view: object) -> None:
    """Let a view grow across its parent instead of hugging its content."""
    view.setContentHuggingPriority_forOrientation_(_LOOSE, _HORIZONTAL)


def shrinkable(view: object) -> None:
    """A loose view that may also be narrower than its single-line text."""
    loose(view)
    view.setContentCompressionResistancePriority_forOrientation_(_LOOSE, _HORIZONTAL)


def fill_column(view: object) -> None:
    """A column whose children span its full width."""
    view.setAlignment_(AppKit.NSLayoutAttributeLeading)
    view.setHuggingPriority_forOrientation_(_HOLD_EDGES, _HORIZONTAL)
    loose(view)


def box_column(view: object) -> None:
    """A full-width column inside a box, inset from the box border."""
    fill_column(view)
    view.setEdgeInsets_((4.0, 6.0, 6.0, 6.0))


def window_column(view: object) -> None:
    """The root column: fills the window, with a margin."""
    fill_column(view)
    view.setEdgeInsets_((16.0, 20.0, 16.0, 20.0))


def fill_row(view: object) -> None:
    """A row whose weighted children share the free width, centred vertically."""
    view.setDistribution_(AppKit.NSStackViewDistributionFill)
    view.setAlignment_(AppKit.NSLayoutAttributeCenterY)
    loose(view)


def top_row(view: object) -> None:
    """A row of panes that keep their tops aligned."""
    view.setDistribution_(AppKit.NSStackViewDistributionFill)
    view.setAlignment_(AppKit.NSLayoutAttributeTop)
    loose(view)


def fill_height_row(view: object) -> None:
    """A row whose children also span its full height, such as a page beside an inspector."""
    top_row(view)
    view.setHuggingPriority_forOrientation_(_HOLD_EDGES, _VERTICAL)
    view.setContentHuggingPriority_forOrientation_(_LOOSE, _VERTICAL)
