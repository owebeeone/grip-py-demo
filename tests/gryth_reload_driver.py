"""Native reload exercise isolated from the test runner's module cache."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def exercise_reload(backend, temp):
    """Edit a private copy of the example plugin while the original desk runs."""
    from contextlib import redirect_stderr
    from io import StringIO
    from unittest.mock import patch

    from grip_gryth_demo import _reload
    from grip_gryth_demo.cli import example
    from gryth_pyrolyze.shell import Shell

    desk = example(backend)
    outline = sys.modules["outline"]
    desk.edit("Field notes", "draft")
    desk.update_appearance(theme="gyldan")
    tab = next(t for t in desk.sessions.values() if t.tool_id == "example.outline.tree")
    tab.read(desk.keys.SELECT_ITEM)("Sources")
    plugin = temp / "outline.py"
    original = Path(sys.modules["outline._plugin"].__file__).read_text(encoding="utf8")
    tick = Shell.tick
    prepare = _reload._prepare
    loaded = []

    def capture(old):
        new, root = prepare(old)
        restored = next(t for t in new.sessions.values() if t.key == tab.key)
        loaded.append((new, restored.title, restored.read(new.keys.SELECTION)))
        return new, root

    def press(shell):
        tick(shell)
        if loaded:
            return
        rail = next(v for v in shell.views.values() if v.kind == "rail")
        plugin.write_text("def invalid(", encoding="utf8")
        with redirect_stderr(StringIO()):
            rail.invoke("reload")
        assert "SyntaxError" in shell.reload_message and sys.modules["outline"] is outline
        plugin.write_text(original.replace('"Outline",', '"New outline title",'), encoding="utf8")
        button = rail.controls["reload"]
        if backend == "qt6":
            button.click()
        elif backend == "appkit":
            button.performClick_(None)
        else:
            button.invoke()

    with (
        patch.object(sys, "path", [str(temp), *sys.path]),
        patch.object(Shell, "tick", press),
        patch.object(_reload, "_prepare", capture),
    ):
        _reload.run_example(desk, seconds=2)
    [(new, title, section)] = loaded
    assert desk.closed and new.closed and not new.errors
    assert (title, section) == ("New outline title", "Sources")
    assert new.host.reload_message == "Reloaded · 1"
    assert new.documents.get()["Field notes"] == "draft"
    assert new.appearance.get().theme == "gyldan"


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        exercise_reload(sys.argv[1], Path(directory))
