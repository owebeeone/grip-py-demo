"""Run with Python 3.12+, uv and a directory of trusted local wheels."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, gettempdir


def check(wheels, directory, backend):
    def run(*args):
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        subprocess.run(args, env=env, cwd=directory, check=True, timeout=180)

    def wheel(name):
        path, = wheels.glob(name + "-*.whl")
        return path

    scripts = directory / "env" / ("Scripts" if os.name == "nt" else "bin")
    suffix = ".exe" if os.name == "nt" else ""
    python = scripts / ("python" + suffix)
    run("uv", "venv", "--python", sys.executable, "env")

    def install(*names):
        run("uv", "pip", "install", "--python", python, *(wheel(n) for n in names))

    install("grip_core_py", "grip_pyrolyze", "pyrolyze", "pyrolyze_gryth")
    run(python, "-I", "-c", """
from importlib.metadata import distribution
from importlib.util import find_spec
from gryth_pyrolyze import Desktop, Navigation
from gryth_pyrolyze.components import welcome_plugin, settings_plugin, help_plugin
assert not distribution("pyrolyze-gryth").entry_points
for name in ("gryth_pyrolyze.cli", "gryth_pyrolyze._reload", "grip_gryth_demo",
             "outline", "inspector", "PySide6"):
    assert find_spec(name) is None, name
""")
    for plugin in ("outline", "inspector"):
        install("gryth_example_" + plugin)
        run(python, "-I", "-c", """
import sys
from gryth import discover, load
name = sys.argv[1]
identity, = [p for p in discover() if p[:2] == ("gryth-example-" + name, name)]
assert callable(load(identity, allow={identity}))
""", plugin)

    providers = ["pyrolyze_qt6"]
    extras = "gryth"
    prefix = ""
    if backend != "qt6":
        providers.append("pyrolyze_" + backend)
        extras += "," + backend
        prefix = backend + "-"
    run("uv", "pip", "install", "--python", python, wheel("grip_py_demo"),
        *(wheel(n) for n in providers), f"grip-py-demo[{extras}]")
    run("uv", "pip", "check", "--python", python)
    run(scripts / f"grip-pyrolyze-{prefix}gryth-demo{suffix}", "--memory", "--seconds", "2")


if __name__ == "__main__":
    # Use extended paths for cleanup of deeply nested compiler caches on Windows.
    prefix = "\\\\?\\" if os.name == "nt" else ""
    with TemporaryDirectory(dir=prefix + gettempdir()) as temp:
        check(Path(sys.argv[1]).resolve(), Path(temp.removeprefix(prefix)), sys.argv[2])
