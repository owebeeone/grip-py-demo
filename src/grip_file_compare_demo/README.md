# File comparison with custom Qt widgets

Compare and edit two text documents side by side in a native Qt app built
with GRIP and PyRolyze. The workflow is inspired by [Meld Qt](https://github.com/Alexander-r/meld-qt).

This demo shows how to integrate custom Qt widgets into a PyRolyze view.
For the same comparison workflow built from generated Qt widgets, see the
[GRIP coordination demo](../grip_file_compare_coordination_demo/README.md).

## Run

From the `grip-py-demo` repository root, start with the editable sample buffers.

```bash
uv run --locked grip-file-compare-demo
```

Pass two paths to open a specific pair of files.

```bash
uv run --locked grip-file-compare-demo left.txt right.txt
```

## Use the comparison

- **Open** a UTF-8 text file in either pane. The view highlights additions,
  deletions, and replacements, and links scrolling through corresponding lines.
  Scroll over either editor or the connector gutter to move both panes.
- Select a change by clicking a highlighted row or its gutter connector.
  **Previous change** and **Next change** move between changes. **Copy ←**
  and **Copy →** apply the selection to the pane the arrow points to.
  A thin marker shows and selects the boundary when the pane has no rows
  in that change.
- Use **Undo** above the edited pane, or use the platform’s standard Undo
  shortcut while that editor has focus. The button is disabled when the
  pane’s undo history is empty. **Save** writes the edited document and
  **Save As** chooses a destination.

Saving preserves a UTF-8 byte order mark and uses the file’s dominant line
ending. Files with Unicode paragraph separators are rejected because the
native editor treats those separators as ordinary line breaks.

## How it works

GRIP atom taps hold the document snapshots and navigation state. A shared
async tap compares the current pair of revisions. A function tap publishes
the comparison that the PyRolyze view binds to the native editors.
`push_grip_context` renders the same toolbar under each pane's GRIP context,
where it reads its state and actions. A destination parameter selects the
left or right document for the toolbar's function tap. Qt holds selection,
scroll position, and undo history as the differences update.

### Integrate the custom widgets

- [`ComparisonWindow`](window.py) subclasses `QMainWindow` so it can override
  Qt’s `closeEvent`. It asks the view whether to discard unsaved edits and can
  cancel the close. Its spec extends the generated window spec with the
  `confirm_close` property while reusing the window’s child layout.
- [`CompareEditors`](widgets.py) packages both editors and the connector gutter
  into one `QWidget` so it can draw connectors using both viewports and link
  their scrolling. Its `comparison` setter applies the diff, and native Qt
  signals send edits, change selections, and undo availability back to the model.

Each widget spec maps a custom kind to its native class and describes which
properties and events PyRolyze can bind. The launcher combines the custom
specs with the generated Qt catalog and gives the result to
`PySide6WidgetEngine`. The `@pyrolyze` wrappers emit the matching custom kinds
through `call_native(UIElement)`, so the view can compose them alongside
generated widgets. [Launcher and registration](main.py)
