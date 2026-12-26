"""Check the sample against installed providers in fresh GUI processes."""

import os
from pathlib import Path
import subprocess
import sys
from importlib.util import find_spec

import pytest


@pytest.mark.parametrize("backend", ["qt6", "tk", "appkit"])
@pytest.mark.parametrize("scenario", ["plugin", "access"])
def test_gryth_reload(backend, scenario):
    if backend == "appkit" and sys.platform != "darwin":
        pytest.skip("AppKit needs macOS")
    if backend == "tk" and sys.platform == "linux" and not os.environ.get("DISPLAY"):
        pytest.skip("Tk needs a display")
    for name in ("gryth_pyrolyze", "outline", "inspector", "pyrolyze_" + backend):
        if find_spec(name) is None:
            pytest.skip(f"Install the gryth and backend extras for {name}")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("gryth_reload_driver.py")), backend, scenario],
        env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYROLYZE_RUNTIME_MODE="transactional"),
        capture_output=True, text=True, timeout=40,
    )
    assert result.returncode == 0, result.stdout + result.stderr
