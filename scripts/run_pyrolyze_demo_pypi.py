#!/usr/bin/env python3
# /// script
# requires-python = ">=3.8"
# dependencies = []
# ///
"""Run the grip-pyrolyze demo against the latest PyPI releases.

Creates a uv virtual environment in ``.venv-pypi`` at the root of this
checkout (only when it is missing or broken), installs this demo into it with
every dependency, ``grip-pyrolyze`` and ``pyrolyze-qt6`` included, upgraded to
the latest PyPI release, and runs ``grip_pyrolyze_demo.main``. The demo is
installed editable, so edits to ``src`` show up on the next run.

It does not depend on the current directory, the shell, an activated virtual
environment or conda environment, ``PYTHONPATH`` and other ``PYTHON*``
settings, or ``UV_*`` settings that change what uv resolves. Any of these
starts it:

    python <path to>/scripts/run_pyrolyze_demo_pypi.py [demo args...]
    uv run <path to>/scripts/run_pyrolyze_demo_pypi.py [demo args...]
    <path to>/scripts/run_pyrolyze_demo_pypi.py [demo args...]

The last form uses the shebang (or the ``py`` launcher on Windows).

uv is taken from ``$UV``, ``PATH``, an installed ``uv`` Python package, or the
usual installer locations; failing those it is installed with pip into
``.venv-pypi-uv``. The venv uses any installed Python 3.12-3.14 (uv downloads
one if there is none); set ``GRIP_DEMO_PYTHON`` to a version request such as
``3.13`` to choose. Python 3.15 is left out because pyrolyze 0.1.0rc3 cannot be
imported there. When the upgrade fails, for example offline, the demo still
runs on what the last successful install left in the venv.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if sys.version_info < (3, 8):
    sys.exit("This script needs Python 3.8 or later to start (or run it with `uv run`).")

REPO_ROOT = Path(__file__).resolve().parents[1]
VENV_DIR = REPO_ROOT / ".venv-pypi"
UV_BOOTSTRAP_DIR = REPO_ROOT / ".venv-pypi-uv"
INSTALLED_MARKER = VENV_DIR / ".grip-demo-installed"
DEMO_MODULE = "grip_pyrolyze_demo.main"

PYPI_INDEX = "https://pypi.org/simple"
DEFAULT_PYTHON = ">=3.12,<3.15"
MIN_UV = (0, 6, 0)
IS_WINDOWS = os.name == "nt"
UV_EXE = "uv.exe" if IS_WINDOWS else "uv"

# Re-fetched from the index on every run so a fresh release is never missed.
TRACKED_PACKAGES = ("grip-pyrolyze", "pyrolyze-qt6", "pyrolyze", "grip-core-py")

# uv settings that change where or how uv works, not what it resolves.
_KEPT_UV_VARS = {
    "UV_CACHE_DIR",
    "UV_CONCURRENT_DOWNLOADS",
    "UV_HTTP_TIMEOUT",
    "UV_INSECURE_HOST",
    "UV_LINK_MODE",
    "UV_NATIVE_TLS",
    "UV_OFFLINE",
    "UV_PYTHON_DOWNLOADS",
    "UV_PYTHON_INSTALL_DIR",
    "UV_PYTHON_INSTALL_MIRROR",
}
# Interpreter settings that only change how output is encoded.
_KEPT_PYTHON_VARS = {"PYTHONIOENCODING", "PYTHONLEGACYWINDOWSSTDIO", "PYTHONUNBUFFERED", "PYTHONUTF8"}
_DROPPED_VARS = {"VIRTUAL_ENV", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "__PYVENV_LAUNCHER__"}


def log(message: str) -> None:
    print(f"[run_pyrolyze_demo_pypi] {message}", flush=True)


def clean_env() -> dict[str, str]:
    """The caller's environment without settings that would leak into the venv."""

    env = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper in _DROPPED_VARS:
            continue
        if upper.startswith("UV_") and upper not in _KEPT_UV_VARS:
            continue
        if upper.startswith("PYTHON") and upper not in _KEPT_PYTHON_VARS:
            continue
        env[key] = value
    return env


def run(cmd: list[str], env: dict[str, str]) -> None:
    print("+", subprocess.list2cmdline(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def uv_version(exe: str, env: dict[str, str]) -> tuple[int, ...] | None:
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True, env=env, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", proc.stdout)
    if proc.returncode != 0 or match is None:
        return None
    return tuple(int(part) for part in match.groups())


def _uv_from_python_package(env: dict[str, str]) -> str | None:
    try:
        proc = subprocess.run(
            [sys.executable, "-c", "import uv; print(uv.find_uv_bin())"],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def _uv_candidates(env: dict[str, str]) -> list[str]:
    candidates = [os.environ.get("UV"), shutil.which("uv"), _uv_from_python_package(env)]
    dirs: list[Path] = []
    try:
        home = Path.home()
        dirs += [home / ".local" / "bin", home / ".cargo" / "bin"]
    except RuntimeError:
        pass
    for var in ("UV_INSTALL_DIR", "XDG_BIN_HOME"):
        if os.environ.get(var):
            dirs.append(Path(os.environ[var]))
    if os.environ.get("CARGO_HOME"):
        dirs.append(Path(os.environ["CARGO_HOME"]) / "bin")
    if IS_WINDOWS:
        for var, pattern in (("APPDATA", "Python/*/Scripts"), ("LOCALAPPDATA", "Programs/Python/*/Scripts")):
            if os.environ.get(var):
                dirs += sorted(Path(os.environ[var]).glob(pattern), reverse=True)
    else:
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    dirs.append(UV_BOOTSTRAP_DIR / "bin")
    candidates += [str(directory / UV_EXE) for directory in dirs]
    return [candidate for candidate in candidates if candidate]


def find_uv(env: dict[str, str]) -> tuple[str, tuple[int, ...]]:
    seen: set[str] = set()
    for candidate in _uv_candidates(env):
        if candidate in seen or not Path(candidate).is_file():
            continue
        seen.add(candidate)
        version = uv_version(candidate, env)
        if version is not None and version >= MIN_UV:
            return candidate, version

    minimum = ".".join(map(str, MIN_UV))
    log(f"no uv {minimum} or later found; installing it with pip into {UV_BOOTSTRAP_DIR}")
    try:
        run(
            [
                sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
                "--upgrade", "--target", str(UV_BOOTSTRAP_DIR), f"uv>={minimum}",
            ],
            env,
        )
    except (OSError, subprocess.CalledProcessError):
        sys.exit(
            f"Could not find or install uv {minimum} or later. Install it "
            "(https://docs.astral.sh/uv/getting-started/installation/) and run this again."
        )
    bootstrapped = str(UV_BOOTSTRAP_DIR / "bin" / UV_EXE)
    version = uv_version(bootstrapped, env)
    if version is None:
        sys.exit(f"pip installed uv, but {bootstrapped} does not run.")
    return bootstrapped, version


def venv_python() -> Path:
    return VENV_DIR / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def venv_works(env: dict[str, str]) -> bool:
    if not venv_python().is_file():
        return False
    try:
        proc = subprocess.run([str(venv_python()), "-I", "-c", "pass"], env=env, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def install(uv: str, env: dict[str, str]) -> bool:
    """Install the demo with the latest PyPI dependencies; False if that failed."""

    # --no-config and --no-sources: this repo's pyproject points the grip and
    # pyrolyze packages at editable sibling checkouts and limits uv to
    # releases older than a week. Neither applies to a PyPI run.
    cmd = [
        uv, "pip", "install", "--no-config", "--no-sources",
        "--python", str(venv_python()),
        "--default-index", PYPI_INDEX,
        "--upgrade",
        *(f"--refresh-package={name}" for name in TRACKED_PACKAGES),
        "--editable", str(REPO_ROOT),
    ]
    try:
        run(cmd, env)
    except (OSError, subprocess.CalledProcessError) as exc:
        if not INSTALLED_MARKER.is_file():
            sys.exit(f"Installing the demo failed ({exc}); see the uv output above.")
        log("upgrading failed; running with the packages from the last successful install")
        return False
    INSTALLED_MARKER.touch()
    return True


def main(argv: list[str]) -> int:
    env = clean_env()
    uv, version = find_uv(env)
    log(f"uv {'.'.join(map(str, version))} at {uv}")

    if not venv_works(env):
        python = os.environ.get("GRIP_DEMO_PYTHON") or DEFAULT_PYTHON
        run([uv, "venv", "--no-config", "--clear", "--python", python, str(VENV_DIR)], env)

    install(uv, env)
    subprocess.run(
        [
            str(venv_python()), "-I", "-c",
            "import importlib.metadata as m, platform, sys\n"
            "print(f'  Python {platform.python_version()}')\n"
            "for name in sys.argv[1:]: print(f'  {name} {m.version(name)}')",
            *TRACKED_PACKAGES,
        ],
        env=env,
        check=False,
    )

    # -I keeps the current directory, user site-packages and PYTHON* settings
    # off the demo's import path; the editable install puts src on it.
    cmd = [str(venv_python()), "-I", "-m", DEMO_MODULE, *argv]
    print("+", subprocess.list2cmdline(cmd), flush=True)
    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
