# File comparison in native AppKit

This is the [Qt file comparison](../grip_file_compare_demo/README.md) rebuilt
on macOS with the generated PyRolyze AppKit library. It reuses the Qt demo's
GRIP graph and documents (`grip_file_compare_demo.model` and `.documents`)
unchanged. Only the view and the native pieces are new.

## Run

From the `grip-py-demo` repository root, with `pyrolyze-appkit` installed:

```bash
python -m grip_file_compare_appkit_demo.main
python -m grip_file_compare_appkit_demo.main left.txt right.txt
python -m grip_file_compare_appkit_demo.main --smoke-seconds 2   # quits by itself
```

Set `PYROLYZE_RUNTIME_MODE=direct` to run in Direct Mode.

## Use the comparison

It works like the Qt demo. Open, Save, Save As and Undo act on the pane they
sit above. Previous change and Next change scroll both panes to the selected
change, and Copy ← and Copy → apply it to the other side. Click a highlighted
line, or a connector in the gutter, to select its change. Scrolling either
editor scrolls the other one to the corresponding line. Closing the window
with unsaved edits asks first.

## How it works

- [`view.py`](view.py) is the authored UI. A `column` holds the toolbars and
  the editor row. Following the layout-mounts Author View, two `code_view`
  editors with `stretch=1` share the row's width around a fixed 46-point
  gutter (`min_width` and `max_width`). The toolbars use the same weights so
  each one stays over its pane.
- The standard PyRolyze `Window` sends title-bar close and Quit requests to
  the view. The view checks for unsaved edits and removes the window when
  closing is approved.
- The editors are bound declaratively. Change bands are `highlights`, with
  the selected change drawn stronger. Navigation and linked scrolling go
  through `top_line`: each pane's `on_scroll` sets state that feeds the other
  pane's `top_line`. Edits arrive through `on_edit`, and `on_select_line`
  selects the change under the caret. A newly opened file is keyed by its
  document generation, so it gets a fresh editor and an empty undo history.
- Each pane records native edits synchronously through
  `NSTextDidChangeNotification`. Grip Pyrolyze's `BufferedTextInput` keeps the
  native draft when the model echoes an older edit and applies external
  replacements such as Copy or a reload.
- The comparison is computed by an async Grip tap. The AppKit host queues
  its notifications on the main thread through the ordinary `use_grip` binding.
- [`native.py`](native.py) adds what the catalog does not provide. It is
  attached through `on_mount`:
  - a separate undo history for each editor, inserted into the responder chain;
  - line-number rulers that repeat the change bands;
  - gutter connectors drawn into a Core Animation sublayer, which the
    engine's child placement leaves alone;
  - the open, save and alert panels.
