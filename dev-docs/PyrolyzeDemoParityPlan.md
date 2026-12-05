# Grip Pyrolyze demo parity

Compare the Pyrolyze entry point in Grip Py Demo at `f135921` with Grip
React Demo at `7a4030d`. Both have a calculator, clock and counter, and
two weather columns with provider selection. The React demo adds the
following behavior.

| Gap in the Pyrolyze demo | Acceptance |
| --- | --- |
| Guided overview and example notes | Navigate from the overview to every example. Each guide explains the interaction and what to look for in the graph. |
| Live graph, JSON dump, and source inspection | Inspect contexts, providers, and current values while the example stays mounted. Refresh the graph, distinguish changed values, export a JSON snapshot, and view the Python source for the active example. |
| Independent Coins columns | Change the two products independently, see streaming values from the selected provider, and stop subscriptions when their scopes close. Verify with the deterministic mock provider. |
| Buffered counter and live description editor | Preserve a focused draft and caret, including an unfinished minus sign. Publish valid count edits and keep the clock in sync. Publish normalized uppercase description text as the user types and show the derived slug and statistics. |

Implementation scope is the Pyrolyze entry point and tests in this repo,
plus a reusable optional debug viewer, its tests, and dependency declaration
in Grip Py. The regular Python demo supplies reusable coin taps and scope
behavior. Grip React Demo, the Grip Py runtime, and the Qt backend are
reference dependencies for this parity work. The Qt package migration can
land separately.

## Phase 1 — Interactive examples reach parity

1. Add the overview and per-example guides. Test navigation to every example
   and keep the existing calculator and weather behavior covered.
2. Add the counter and description editing model, with derived results in
   Grip. Connect it to native editing and verify user edits, commit behavior,
   caret position, and model updates with a Qt interaction test.
3. Reuse the existing Python coin taps and scope patterns for two independent
   columns. Test seeded products, switching products independently, and
   explicit teardown of stream subscriptions with mock data. Steps 2 and 3
   can proceed independently.

## Phase 2 — Inspect the live demo

1. Build a reusable read-only graph viewer in Grip Py over the existing
   `GripGraphDumper.dump()` API. Start with refreshable contexts, taps and
   value previews, with changes indicated between snapshots. Retain the
   dumper's key registry across refreshes and use bounded previews. Use the
   same snapshot for JSON export. Test the viewer with an in-memory graph
   fixture before integrating it into the demo.
2. Add Graph and View Code controls that keep the example mounted. Show the
   actual Python UI and provider sources for the selected example. Verify
   graph refresh, JSON export, and preservation of edits while opening and
   closing either view. Confirm that the installed demo can read the bundled
   source files.

Aim for fewer than 500 hand-edited lines per step. Split the graph model and
the Qt presentation if they need separate changes to stay reviewable.

## Grip Py debug tooling

Grip Py owns the snapshot model and optional Qt viewer. The model can be used
without a GUI dependency. A downstream application can embed
`grip_core.debug.qt.GripGraphView` or run it as a separate Qt window with its
own in-process Grip runtime. The demo owns its inspector toolbar, source
view, and integration with the retained example layout.

## Implementation evidence

The Pyrolyze entry point opens on the overview and links to all four examples.
It preserves native edit drafts across inspector operations while Grip receives
valid count and normalized description updates. Coin scopes use the regular
demo's provider factories. Their bindings and subscriptions are detached when
leaving Coins and on application shutdown.

The desktop inspector uses the Grip Py Qt tree viewer to display context
relationships, providers, consumer values, and changes. The graph and source
share a dock outside the retained example tree. JSON export uses the displayed
graph frame while the graph is open. Code inspection reads the shipped Python
UI and provider files.

On macOS with CPython 3.12, Grip Py passed 149 tests and the demo passed 26.
A clean wheel installation passed 12 viewer and demo interaction tests
outside the source checkout. The installed console command launched the
overview and exited cleanly. A core-only Grip Py installation captured a graph
without Qt installed. Coin interaction tests used MockCoin. Live exchange
availability was outside those checks.

## Runtime test shutdown diagnostic

The runtime-only Grip Py suite passed all 146 tests and reported a pending
`Drip._run_async_subscription` task at interpreter shutdown. The viewer and
demo interaction suites exited without this diagnostic. The runtime test's
subscription ownership and teardown are a separate follow-up. The observed
diagnostic did not block the demo or viewer acceptance checks.
