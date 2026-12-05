"""Run the grip-pyrolyze demo against the latest PyPI releases.

Creates a uv virtual environment in ``.venv-pypi`` (only when it does not
exist), installs or upgrades the latest PyPI releases of ``grip-pyrolyze`` and
``pyrolyze-qt6`` (plus the demo's other runtime dependencies) into it, and runs
``grip_pyrolyze_demo.main`` from this checkout's ``src`` directory.

The environment is kept apart from the development ``.venv``, which ``uv sync``
fills with editable installs of the sibling workspace repositories.

Usage (from anywhere; needs ``uv`` on PATH):

    python scripts/run_pyrolyze_demo_pypi.py [args passed to the demo...]

Set ``GRIP_DEMO_PYTHON`` to choose the interpreter for a new venv; the default
is 3.14. Python 3.15 is not used by default because the pyrolyze import hook
recurses there. Delete ``.venv-pypi`` to recreate the venv with another Python.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VENV_DIR = REPO_ROOT / ".venv-pypi"
SRC_DIR = REPO_ROOT / "src"

PYPI_PACKAGES = [
    "grip-pyrolyze",
    "pyrolyze-qt6",
]
# Other imports of grip_pyrolyze_demo and the grip_py_demo modules it reuses.
EXTRA_PACKAGES = [
    "grip-core-py[debug]",
    "httpx>=0.27",
    "websockets>=13",
]
DEFAULT_PYTHON = "3.14"
_SHOW_VERSIONS = (
    "import sys, importlib.metadata as m; "
    "[print(' ', n, m.version(n)) for n in sys.argv[1:]]"
)


def run(cmd: list[str], **kwargs: object) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)  # type: ignore[arg-type]


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def main() -> int:
    uv = shutil.which("uv")
    if uv is None:
        print("error: uv is not on PATH (see https://docs.astral.sh/uv/)", file=sys.stderr)
        return 1

    # --no-config: this repo's pyproject sets tool.uv.exclude-newer and local
    # editable sources for development; neither applies to a PyPI run.
    if not venv_python().exists():
        python = os.environ.get("GRIP_DEMO_PYTHON", DEFAULT_PYTHON)
        run([uv, "venv", "--no-config", "--python", python, str(VENV_DIR)])

    run(
        [
            uv,
            "pip",
            "install",
            "--no-config",
            "--python",
            str(venv_python()),
            "--upgrade",
            *(f"--refresh-package={name}" for name in PYPI_PACKAGES),
            *PYPI_PACKAGES,
            *EXTRA_PACKAGES,
        ]
    )
    run(
        [str(venv_python()), "-c", _SHOW_VERSIONS, *PYPI_PACKAGES, "pyrolyze", "grip-core-py"],
    )

    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(SRC_DIR), env.get("PYTHONPATH", "")) if p
    )
    cmd = [str(venv_python()), "-m", "grip_pyrolyze_demo.main", *sys.argv[1:]]
    print("+", " ".join(cmd), flush=True)
    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
