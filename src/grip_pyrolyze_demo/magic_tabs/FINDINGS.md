# Magic Tabs demo follow-ups

## Deferred drag image

- [ ] Keep a drag image immediately beneath the pointer throughout a tear-off,
  including outside the workbench and across displays. The in-pane label is
  drawn inside the workbench, so the pointer can appear alone after it leaves.
  Verify that the image stays clear of hit testing and disappears on drop,
  cancellation and focus loss in Qt, AppKit and Tk. Window placement is
  independent and already uses the release point.

## Other findings

The following observations concern the workspace versions used to run the demo.

- **Empty splits.** Splitting Composite Panels to the left of Live Graph and
  returning it to the example strip left an empty region in the workbench.
  Hiding it alone still triggered the compact profile by the third repetition.
  The demo prunes abandoned splits at placement commit and retains the homes of
  floating tabs. A supported workbench policy for collapsing empty regions
  would remove the need for the private placement hook.
- **AppKit layout.** A live update put the manually positioned panes back
  in the horizontal stack. In a 1300-point dock the inspector shrank from
  519 to 189 points. The demo reapplies the adapter's layout after callbacks.
  The adapter could own pane placement across reconciliation and offer a
  public outside-drop callback. The demo currently uses adapter internals
  for both, so retest when updating the workspace.
- **Small panes.** The Qt Weather readings were clipped when Calculator
  occupied the bottom half. Consider scrolling or a compact weather view.
  This affects readability in small splits and is independent of tab placement.
- **Local environment.** The offline lock check reported a difference between
  the AppKit checkout version and the locked version. Frozen installation
  worked. Reconcile package metadata when updating the lockfile. The combined
  macOS test run aborted during Tk host creation in the original Tk tests.
  Those tests passed in a separate process. Investigate native event loop
  isolation before relying on the combined run.
