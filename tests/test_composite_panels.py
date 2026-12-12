"""Exercise the installed demo on a fresh GUI event loop per toolkit and mode."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("mode", ["direct", "transactional"])
@pytest.mark.parametrize("backend", ["qt", "tk", "appkit"])
def test_composite_panel(backend, mode):
    if backend == "appkit":
        if sys.platform != "darwin":
            pytest.skip("native AppKit")
        pytest.importorskip("pyrolyze_appkit")
    if backend == "tk":
        pytest.importorskip("tkinter")
        pytest.importorskip("pyrolyze_tk")
        if sys.platform == "linux" and not os.environ.get("DISPLAY"):
            pytest.skip("Tk needs a display")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("panel_driver.py")), backend],
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": mode},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
