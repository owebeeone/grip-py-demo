"""Exercise the Magic Tabs workspace in an isolated native event loop."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("backend", ["qt", "tk", "appkit"])
def test_magic_tabs(backend):
    if backend == "appkit" and sys.platform != "darwin":
        pytest.skip("native AppKit")
    if backend == "tk":
        pytest.importorskip("tkinter")
        if sys.platform == "linux" and not os.environ.get("DISPLAY"):
            pytest.skip("Tk needs a display")
    toolkit = "pyrolyze_qt6" if backend == "qt" else f"pyrolyze_{backend}"
    pytest.importorskip(toolkit)
    if importlib.util.find_spec("pyrolyze.magic_tabs") is None:
        pytest.skip("requires the Magic Tabs workspace")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("magic_tabs_driver.py")), backend],
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": "transactional"},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
