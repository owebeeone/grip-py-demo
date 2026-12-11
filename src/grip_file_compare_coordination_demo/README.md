# File comparison with GRIP coordination

GRIP coordinates two editable Qt panes, their linked scrolling, and the
gutter that connects corresponding changes. The view is built from stock
generated Qt widgets. Both demos share the same file actions and comparison
toolbar. For custom widget registration, see the
[custom Qt widgets demo](../grip_file_compare_demo/README.md).

## Run

From the repository root, run the demo with the bundled
[left](samples/left.txt) and [right](samples/right.txt) samples.

```bash
uv run --locked grip-file-compare-coordination-demo
```

Or pass two UTF-8 text file paths.

```bash
uv run --locked grip-file-compare-coordination-demo left.txt right.txt
```

Use **Open…** to replace either pane, **Save** to write the current file, or
**Save As…** to choose a destination. The default samples open as untitled
buffers, so saving them asks for a path. Replacing a file or closing the window
asks for confirmation when it would discard edits. The shared PyRolyze
window API sends close requests to the view, which removes the window when
the user confirms. [Window declaration](view.py)

Use the [shared walkthrough](../../README.md#file-comparison) to try editing,
change selection, Undo, and linked scrolling in both demos.

## How it works

1. The view renders the same editor and controls under named `left` and
   `right` GRIP child contexts. Each instance reads the same GRIP names and
   gets its own pane’s state and actions. A generated splitter holds the
   `CQPlainTextEdit` panes and a generated `CQLabel` shows the connector
   gutter. [View](view.py)
2. The shared file model owns the diff, selected change, and file and copy
   operations. Each pane reports its text, undo availability, viewport, and
   selections through GRIP. The coordination model maps the first visible
   line of one pane to a scroll target in the other. [Model](model.py)
3. Each adapter seeds its editor’s text when it mounts and applies highlights,
   scroll targets, and Undo commands on the Qt thread. The gutter adapter
   sends click selections and wheel input to the model. The editors keep their
   native text buffers and undo history as the comparison updates.
   [Qt adapters](qt_ports.py)
