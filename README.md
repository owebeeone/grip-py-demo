# grip-py-demo

## Interactive graph

Run one of these commands with the matching workspace members installed.
Select a node, drag to reposition it, scroll to zoom or press Home to fit.
Both layouts use the same graph and interaction code on every backend.

```sh
uv run --extra graph grip-graph-demo qt6 --layout force
uv run --extra graph --extra tk grip-graph-demo tk --layout hierarchy
uv run --extra graph --extra appkit grip-graph-demo appkit --layout force
```

## Gryth plugin desk

The [Gryth sample](src/grip_gryth_demo/README.md) combines Welcome, Help and Settings with the independently packaged Outline and Inspector plugins. With the matching PyRolyze and Gryth checkouts in the workspace, run one of these commands from this repository.

```sh
uv run --extra gryth grip-pyrolyze-gryth-demo
uv run --extra gryth --extra tk grip-pyrolyze-tk-gryth-demo
uv run --extra gryth --extra appkit grip-pyrolyze-appkit-gryth-demo
```

For a wheel install use `grip-py-demo[gryth]`, `grip-py-demo[gryth,tk]` or `grip-py-demo[gryth,appkit]` with matching local wheels for the framework, providers, `pyrolyze-gryth`, `gryth-example-outline` and `gryth-example-inspector`. Run the same commands without the uv prefix. Add `--memory --seconds 3` for a temporary smoke run. Tk requires Tcl/Tk and AppKit requires macOS. The lower-level Magic Tabs demos are independent of Gryth.

## Other demos

Qt, Tk and macOS AppKit desktop demos of [GRIP for Python](https://github.com/owebeeone/grip-py)
(`grip-core-py`, import package `grip_core`):

- **`grip-py-demo`** (`src/grip_py_demo`): plain PySide6. Widgets subscribe to
  drips and update themselves explicitly; there is no UI framework layer.
- **`grip-pyrolyze-demo`** (`src/grip_pyrolyze_demo`): the same examples
  written as [pyrolyze](https://github.com/owebeeone/pyrolyze) components
  with [`grip-pyrolyze`](https://github.com/owebeeone/grip-pyrolyze) hooks,
  rendered by the [`pyrolyze-qt6`](https://github.com/owebeeone/pyrolyze-qt6)
  backend. It opens on an overview page and has a separate inspector window that
  shows the live GRIP graph, the source of the current page and its
  providers, and dumps the graph to JSON.
- **`grip-pyrolyze-tk-demo`** (`src/grip_pyrolyze_tk_demo`): the Overview,
  Clock, Calculator, Weather, Coins and Composite Panels pages use native Tk widgets.
  It shares the Qt edition's GRIP runtime and data providers.
- **`grip-financial-charts-demo`** (`src/grip_financial_charts_demo`): a
  standalone PyRolyze example that plots ticker history in a native Qt chart.
  The view subscribes to GRIP values for the chart controls and history.
  [Demo README](src/grip_financial_charts_demo/README.md)
- **`grip-harmonic-oscillator-demo`** (`src/grip_harmonic_oscillator_demo`):
  an animated damped oscillator with a displacement plot and spring controls.
  [Demo README](src/grip_harmonic_oscillator_demo/README.md)
- **`grip-file-compare-demo`**: build and register custom Qt widgets for a
  two-way text comparison with file actions and change copying.
  [Custom Qt widgets guide](src/grip_file_compare_demo/README.md)
- **`grip-file-compare-coordination-demo`**: coordinate two stock Qt editors
  through GRIP to show differences, select changes, and link scrolling.
  [GRIP coordination guide](src/grip_file_compare_coordination_demo/README.md)
- **`grip-pyrolyze-appkit-demo`** (`src/grip_pyrolyze_appkit_demo`), macOS
  only: the pyrolyze demo's pages and inspector rendered with native AppKit
  controls by [`pyrolyze-appkit`](https://github.com/owebeeone/pyrolyze-appkit).
  It shares the Qt edition's GRIP runtime and data providers.
- **`grip-file-compare-appkit-demo`** (`src/grip_file_compare_appkit_demo`),
  macOS only: the two-way file compare with AppKit editors, line-number
  rulers and a connector gutter, laid out with AppKit layout mounts.
  [Demo README](src/grip_file_compare_appkit_demo/README.md)
- **`grip-appkit-observatory-demo`** (`src/grip_appkit_observatory_demo`),
  macOS only: a night-sky observing planner built from distinctly AppKit
  controls (graphical calendar and clock, level indicators, token field,
  circular slider, path control, color well) driven by derived PyRolyze state.

## What the demos show

- **Clock**: a clock tap that follows the wall clock, and a counter. The clock
  is shown only while the count is even, so its subscription comes and goes.
  The pyrolyze demo also derives a slug and text statistics from an editable
  description.
- **Calculator**: the display value and the button actions (callable grips)
  both come from one calculator tap.
- **Weather**: two independent location columns (`A` and `B`) and a header
  temperature. A shared provider choice switches every context between
  `meteo` and `mock`:
  - `meteo` geocodes the location, then fetches the weather from
    [Open-Meteo](https://open-meteo.com/). Results are cached; a failed fetch
    is retried a few seconds later.
  - `mock` computes deterministic weather from the location name.
- **Coins**: two independent markets, each with its own product (`BTC-USD`,
  `ETH-USD`, `SOL-USD`, `DOGE-USD`) and price stream: `MockCoin` (local,
  deterministic) or the public Coinbase and Binance websocket tickers. Live
  feeds need network access and depend on the exchange being reachable.
- **Composite Panels** in the Qt, Tk and AppKit PyRolyze demos shows how
  one component can place controls in different rows and react to a live theme.

## Requirements

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- Dependencies, installed by uv: `grip-core-py[debug]`, `grip-pyrolyze`,
  `pyrolyze`, `pyrolyze-qt6>=0.1.1,<0.2`, `PySide6>=6.6`, `httpx>=0.27`
  and `websockets>=13`. The Tk edition adds `pyrolyze-tk` via the `tk` extra.

`pyproject.toml` takes `grip-core-py`, `grip-pyrolyze`, `pyrolyze` and
`pyrolyze-qt6` from the sibling checkouts (`../grip-py`, `../grip-pyrolyze`,
`../pyrolyze`, `../pyrolyze-qt6`) as editable installs, so run these commands
in this repository inside the GWZ workspace that holds those siblings.
The `tk` extra also uses the sibling `../pyrolyze-tk` checkout, and the
macOS-only `appkit` extra the sibling `../pyrolyze-appkit` checkout.

## Install

From the root of this repository:

```bash
uv sync --locked
```

## Run

```bash
uv run --locked grip-py-demo          # plain PySide6 demo
uv run --locked grip-pyrolyze-demo    # pyrolyze demo
```

Module mode works too: `uv run --locked python -m grip_py_demo.main` or
`uv run --locked python -m grip_pyrolyze_demo.main`. `Ctrl-C` (`SIGINT`) shuts
either app down cleanly.

To run the pyrolyze demo on the latest PyPI releases of its dependencies
instead of the sibling checkouts:

```bash
uv run scripts/run_pyrolyze_demo_pypi.py
```

The script uses a virtual environment in `.venv-pypi`. When creating it,
the script accepts Python 3.12 through 3.15 by default. Set
`GRIP_DEMO_PYTHON` to choose a version for a new environment.

### Magic Tabs editions

These separate launchers use the workspace checkouts of PyRolyze and its
native adapters. The standard launchers keep their existing tab bars and
inspector windows. Run these from this repository with Python 3.12 and
the transactional runtime. AppKit requires macOS.

```bash
export PYROLYZE_RUNTIME_MODE=transactional
uv run --frozen --python 3.12 grip-pyrolyze-magic-tabs-demo --mock
uv run --frozen --python 3.12 --extra tk grip-pyrolyze-tk-magic-tabs-demo --mock
uv run --frozen --python 3.12 --extra appkit grip-pyrolyze-appkit-magic-tabs-demo --mock
```

Use `--tab clock` to start on Clock & Counter. The examples share one GRIP
session. Live Graph and Example Source can move independently. Example Source
follows the most recently selected example.

- Drag a tab over a pane and choose **Join tabs** or a split direction.
  Drop directly on a strip for a specific insertion point. Moving the last
  tab out frees the pane's space.
- Open **Tabs** to reach every tab in a crowded pane, preview a selection
  and press Enter to choose or Escape to cancel.
- Drag the divider between panes to resize them horizontally or vertically.
  Release to keep the new proportions. Press Escape during a drag to cancel.
- Drag beyond the window and release to float a tab with the title bar
  centred under the pointer. Close the floating window to dock it again. **Float tab** and **Dock tab** act on the active tab.
- **Reset tabs** docks floating tabs and restores the initial groups,
  proportions and selection in the same window. The display, window position,
  window size and GRIP values stay as they were.

### Inspect a running example

In Qt and AppKit, choose **Show Graph** or **View Code** to open a separate
inspector window. The two actions share one window. Switch examples to
follow the current page in the source view. Closing the inspector keeps the
example running at the same size. Closing the main window closes both.
**Dump Graph** saves a JSON snapshot even if the inspector is closed.

Both demos use PyRolyze’s reactive `Window` API. The main window renders
an inspector under `mount(child_windows)` while a view is selected.
The inspector’s close request clears that selection. See the
[Qt UI](src/grip_pyrolyze_demo/ui.py) and
[AppKit UI](src/grip_pyrolyze_appkit_demo/ui.py).

### Composite Panels

Open **Composite Panels** from the overview or the tab bar. Click **Count 0**
a few times, then **Move counter**. The panel forwards its named `tools`
mount from the header to the footer. The counter keeps its value and still
responds. The theme label and the two actions use the default body mount.

Choose **Switch theme** to change the header, body and footer between Ocean
and Plum. The rest of the application keeps its usual appearance. AppKit
and Tk on macOS keep native button colors for readability. In the inspector,
look for `PanelTheme` in the live graph and open the page source to see the
shared component and its toolkit-specific widgets.

The page needs PyRolyze's authored mounts and Grip PyRolyze's appearance
API. Use the matching sibling checkouts to try it. With older packages that
lack those APIs, the demo omits the tab.

### Qt multi-window demo

```bash
uv run --locked python scripts/qt_multi_window_demo.py
```

Three independent windows open under one PyRolyze root. The main window can
open another independent window or an owned window. Confirming a close
request closes the main window and its owned windows. Independent windows
stay open. [Window declarations](scripts/qt_multi_window_view.py)

### Tk edition

Run with a Python installation that includes Tcl/Tk and an available desktop
display. `python -m tkinter` opens a small test window when Tk is available.

```bash
uv run --locked --extra tk grip-pyrolyze-tk-demo
```

Use the Overview buttons or the tab bar to open each page. Weather uses the
same shared provider selection and independent A/B locations as the Qt
edition. Coins keeps its product and source settings independent for each
market and releases both streams when you leave the page. Choose `mock`
weather and `MockCoin` for deterministic data without network access.
The **Inspector** shows the live GRIP graph and source for the current page.
Use **Dump Graph** to save a JSON snapshot.

### AppKit editions (macOS)

```bash
uv run --locked --extra appkit grip-pyrolyze-appkit-demo --mock --tab panels
uv run --extra appkit grip-file-compare-appkit-demo
uv run --extra appkit grip-appkit-observatory-demo
```

They need the AppKit catalog kinds in the sibling `pyrolyze-appkit` checkout.
Each accepts `--smoke-seconds N` to quit on its own after N seconds.

### Financial charts

The demo starts with simulated daily prices and volumes.

```bash
uv run --locked --extra financial-charts grip-financial-charts-demo
```

Add and remove ticker series, select closing prices or volume, and set each
series' color and exponential moving average. GRIP atom taps hold the chart
settings. A shared async tap loads each ticker's history and provides its
request status. Function taps derive the curves and axis label. PyRolyze
binds those GRIPs to the native Qt plot. Use `--live` to choose Yahoo Finance
as the source for the same view.

```bash
uv run --locked --extra financial-charts --extra yahoo-finance grip-financial-charts-demo --live
```

The chart is based on [Edifice’s financial charts example](https://github.com/pyedifice/pyedifice/blob/master/examples/financial_charts.py).

### Harmonic oscillator

```bash
uv run --locked --extra harmonic-oscillator grip-harmonic-oscillator-demo
```

Use **Play**, **Pause**, and **Reset** to control the animation. Adjust the
angular frequency and damping to redraw the displacement curve and restart
at time zero. A GRIP async stream tap supplies clock ticks while playing.
Function taps derive the moving marker and the displacement curve separately.
The example is based on [Edifice’s harmonic oscillator](https://github.com/pyedifice/pyedifice/blob/master/examples/harmonic_oscillator.py).

### File comparison

Run both demos on the same pair of sample files to compare the approaches.

```bash
samples=src/grip_file_compare_coordination_demo/samples
uv run --locked grip-file-compare-demo "$samples/left.txt" "$samples/right.txt"
uv run --locked grip-file-compare-coordination-demo "$samples/left.txt" "$samples/right.txt"
```

1. Edit a line that matches in both panes and watch a new difference appear.
2. Click a highlighted row or gutter connector to select a change.
3. Click **Undo** above the edited pane to restore the line.
4. Scroll either editor and watch the other follow the corresponding lines.

Both demos open and save files and copy changes between panes. Use **Save As**
to save a separate copy when working with the repository samples. Run either
command without paths to open its default sample buffers.

## Test

```bash
uv run --locked --with pytest pytest -q
```

Include `--extra financial-charts` or `--extra harmonic-oscillator` to
exercise the plotting demos' UI tests. Include `--extra tk` to run the Tk
demo tests when Tcl/Tk and a display are available.

To check both runtime modes for Composite Panels on macOS, run the native
tests in separate processes with the following command.

```bash
uv run --locked --extra tk --extra appkit --with pytest python -m pytest -q tests/test_composite_panels.py
```

On a machine without a display, set `QT_QPA_PLATFORM=offscreen` (the test
suite defaults to it). The tests stub the Open-Meteo calls and refuse to open
real HTTP clients, so they need no network access.

## Project layout

- `src/grip_py_demo/shared/`: code shared by the main demos
  - `taps.py`: clock, calculator and formula (`mock`) weather taps
  - `openmeteo_taps.py`: Open-Meteo geocoding and weather taps
  - `cointaps.py`: MockCoin, Coinbase and Binance stream taps
  - `constants.py`: the weather location list
- `src/grip_py_demo/`: plain PySide6 demo
  - `grips.py`: grip catalog in the app's own registry
  - `demo_runtime.py`: runtime wiring and the test-facing API
  - `controller.py`: drip subscriptions to UI change signals
  - `ui.py`: widget tree and per-section updates
  - `main.py`: entry point
- `src/grip_pyrolyze_demo/`: pyrolyze demo
  - `grips.py`: grip catalog in the `grip-pyrolyze` default registry
  - `demo_runtime.py`: runtime wiring and the test-facing API
  - `coin_scopes.py`: per-visit matching contexts for the Coins page
  - `description.py`: description slug and statistics taps
  - `ui.py`: pyrolyze components for every page
  - `editors.py`: keeps line-edit drafts while values update
  - `inspection.py`, `source_view.py`: the inspector window
  - `guides.py`: overview page text
  - `main.py`: entry point and Qt host
- `src/grip_pyrolyze_tk_demo/`: Tk views, host integration and inspector for the
  shared PyRolyze demo runtime
- `src/grip_financial_charts_demo/`: financial chart view, GRIP model and
  simulated/Yahoo Finance history providers
- `src/grip_harmonic_oscillator_demo/`: oscillator simulation and Qt view
- `src/grip_file_compare_demo/`: file comparison model and custom Qt widgets
- `src/grip_file_compare_coordination_demo/`: stock Qt editors, pane adapters,
  and GRIP comparison and scroll coordination
- `scripts/run_pyrolyze_demo_pypi.py`: runs the pyrolyze demo on PyPI releases
- `tests/`: runtime, UI, tap and entry-point tests

## License

LGPL-2.1-or-later (see `LICENSE`).
