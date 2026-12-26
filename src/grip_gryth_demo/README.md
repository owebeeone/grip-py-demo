# Gryth sample desk

Install the demo with the `gryth` extra. Add `tk` for Tk or `appkit` on macOS. The backend launchers run the example by default. Use `gryth qt6`, `gryth tk` or `gryth appkit` for the stock desk. Add `--example` to those commands for the example. Use `--memory` for temporary state or `--seconds 5` for a timed run.

Press **Control-Tab** for the next tab or **Control-Shift-Tab** for the previous one, including on macOS. Within a pane both wrap in tab order. From the sidebar, shortcuts use the active multi-tab pane or the first pane with multiple tabs. Left and Right also work when the strip has keyboard focus. Plain arrows in an editor stay with that editor. The optional tab list is off by default. Use `--tab-chooser` or pass `show_tab_chooser=True` to Desktop to enable it.

1. Start in **Welcome**. The workspace name and counts are live GRIP values. Select the **Outline** tab and choose **Sources**, type a note and choose **Inspect this view**. Change the selection again.
2. Choose **Gryth → New outline** or press Ctrl+Shift+O (Command+Shift+O on Mac). The note is shared. Individual selections are independent. Switch the Inspector source, then pin it.
3. Use **Split** and **Unsplit / Join** in the left rail. Join combines neighbouring panes and preserves their tabs. Drag a tab outside the main window and release to float it. A label follows the pointer across windows. To bring it back, drag **Drag to dock** in the title bar (AppKit, Qt 6.9+ on Windows and macOS, recent Windows Tk and Aqua Tk 9) or in the separate strip on other systems onto a tab strip, a centre target to join, or an edge target to split. On Windows, dragging the grip temporarily hides the floating window to expose the destination. Escape or releasing outside a valid destination brings it back. Dragging the native title bar still moves the window. Closing a floating window closes only its tab. To close a docked tab, use the × on the selected or hovered tab, **Command-W** on macOS, **Control-W** on Windows or Linux, or **Close tab** in the sidebar. In tightly compressed strips the × can be hidden to leave room for the label. Other instances and the plugin registration stay available.
4. The demo starts with the Gryth debug rail open. Choose **Return to application** and then **Gryth → Show Gryth debug panel** to switch back. Resize with the sidebar edge or its arrow keys, try read-only mode, collapse and return. The stock composition disables developer access.
5. Open **Settings**. Change a preset, UI scale, font scale or the wallpaper toggle. Under **Animations**, **System** (default) shows **Off** when the OS requests reduced motion and **Medium** otherwise. Choose **Fast**, **Medium** or **Slow** to allow motion for this desk even over Remote Desktop. **Off** stops animations. Return to **System** to follow the OS again. Collapse and expand the debug sidebar or reorder two tabs to compare speeds. Dragging the sidebar divider always resizes the workspace directly. Each Settings action opens a new tab. All copies edit the same GRIP value. Use the Windows list to reveal an existing tab.

   Saved desks remember the choice. Older records used Medium as an implicit default, so those reopen on System. Previously saved Fast, Slow and Off choices are preserved.

   Change **Theme** with a tab floating to compare the main and floating title bars. On Windows 11, Qt and Tk request the palette’s canvas and text colours for both native captions. Windows high contrast takes priority. Older systems can retain native colours. AppKit uses the canvas behind native controls and selects Aqua or Dark Aqua.
6. Choose **Clear active document** in the application menu. New Outline is unavailable until you open Field notes again. Help stays available.

### Reloading the example

Save your Python edits and click **Reload** near the top of the Gryth debug sidebar.
The example reimports Gryth, Outline and Inspector
in the same Python process. It rebuilds the windows from the current layout, including
in-memory notes, Outline selections and the theme. A counter confirms each reload.
If an import fails, the existing desk stays open. Fix the error shown in the
console and click **Reload** again.

When embedded with `example(backend, grok=graph)`, register the application's
`AccessPolicy` on `graph.main_home_context` with `Keys(graph.get_registry()).ACCESS`
before opening the desk. Reload keeps the same graph, policy registration and local
read-only switch. Losing the host registration prevents reload.

Restart the process for changes to the reload driver, `gryth` contracts, Gryth's tab binding module, GRIP, PyRolyze,
desktop providers or the underlying toolkit libraries. The button is only
available in the example.

The default desk file is `.gryth/<backend>.json` under the user's home directory. It holds layout, tool links and appearance. **Demo document notes are memory-only**. Reset keeps those notes in the current process, clears the local desk and restores the startup layout and display defaults. A host-provided appearance atom survives reset. Memory-only desks disable reset. Avoid simultaneous writers to the same file.

Custom wallpaper requires an explicit HTTPS host allowlist, for example `--image-host images.example.org`. Only approve trusted public image hosts. Input URLs are stored with local preferences, so avoid tokens and secrets. Redirects are disabled. The loader limits input bytes, image formats and pixel count. Clearing the URL restores the scheme illustration or plain background. The wallpaper spans the desk and shows through the command bar and empty panes. Moving a splitter reveals a different portion of the same image. The host has one desktop and no cross-desktop panning.

## Check a wheel install

Build one wheel per project with `uv build --wheel` from each checkout and collect them in a trusted directory. Include grip-core-py, grip-pyrolyze, pyrolyze, pyrolyze-qt6, the requested additional provider, pyrolyze-gryth, gryth-example-outline, gryth-example-inspector and grip-py-demo. From the demo repository run `python tests/check_gryth_wheels.py wheelhouse qt6` (or `tk`, `appkit`). Each run creates a fresh environment outside the source tree, checks the library in isolation, loads each plugin by entry point and opens the installed launcher. Third-party dependencies come from the configured package index.
