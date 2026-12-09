"""The AppKit edition of the GRIP and PyRolyze desktop demo.

It reuses the Qt edition's toolkit-neutral modules by import: ``DemoRuntime``,
the grips, the coin scopes, the guides and the source-view helpers in
``grip_pyrolyze_demo``. Only the authored UI (``ui.py``) and the host differ.

Run it with ``python -m grip_pyrolyze_appkit_demo.main`` (``--mock`` for offline
weather, ``--tab weather`` to open a page, ``--smoke-seconds N`` to quit after N
seconds).

Differences from the Qt edition:

- The tab bar is one segmented control instead of a row of push buttons, and
  the weather provider is a segmented control instead of two buttons. Both do
  the same as the Qt buttons.
- The live graph is indented text in a read-only code view, refreshed every
  0.7 s, with a change marker per value, not ``GripGraphView``'s tree. The
  catalog has no outline or table kind.
- The inspector is a pane at the right of the page, not a dock widget, and the
  inspector buttons sit in a row at the bottom of the window, not a toolbar.
- Text fields commit their draft when editing ends, as in Qt, through an
  ``NSControlTextDidEndEditingNotification`` observer, because the catalog's
  ``text`` kind has no end-of-editing event.
- GRIP stream notifications from worker threads reach the UI through the
  host's own flush poster, which hops to the main thread; ``mount_root``'s
  poster accepts main-thread flushes only.
- The minimum window size is 900x620 rather than 980x680.

It needs the pyrolyze-appkit catalog kinds ``segmented``, ``popup``,
``paragraph``, ``code_view`` and ``box``. At the time of writing they exist only
in the pyrolyze-appkit working tree (see its
``dev-docs/AppKitDemoCatalogAdditions.md``), so an ``appkit`` extra that names a
released pyrolyze-appkit will not work until that catalog work is released.
"""

# Import core before loading the #@pyrolyze authored modules.
import pyrolyze  # noqa: F401
