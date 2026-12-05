"""Both demo apps share one copy of the taps, constants and coin taps."""

from __future__ import annotations

import ast
import os
import subprocess
import sys


def test_both_apps_use_the_same_tap_classes() -> None:
    import grip_py_demo.demo_runtime as plain
    import grip_pyrolyze_demo.coin_scopes as coin_scopes
    import grip_pyrolyze_demo.demo_runtime as pyrolyze

    for name in ("LocationToGeoTap", "OpenMeteoWeatherTap", "CalculatorTap", "ClockTap", "FormulaWeatherTap"):
        assert getattr(pyrolyze, name) is getattr(plain, name)
    assert pyrolyze.LOCATION_OPTIONS is plain.LOCATION_OPTIONS
    assert coin_scopes.MockCoinTapFactory is plain.MockCoinTapFactory


def test_pyrolyze_demo_does_not_load_the_plain_demo() -> None:
    probe = (
        "import sys\n"
        "import grip_pyrolyze_demo.main\n"
        "print(sorted(name for name in sys.modules if name.startswith('grip_py_demo')))\n"
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    result = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, env=env, timeout=120, check=True,
    )
    loaded = ast.literal_eval(result.stdout.strip().splitlines()[-1])
    assert loaded, result.stdout
    plain_app_modules = [
        name for name in loaded if name != "grip_py_demo" and not name.startswith("grip_py_demo.shared")
    ]
    assert plain_app_modules == []
