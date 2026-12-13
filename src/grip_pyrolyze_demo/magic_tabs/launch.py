"""Keep each demo independent of the optional native backends."""

import argparse
from importlib import import_module
from importlib.util import find_spec

from pyrolyze.runtime import is_direct_mode

from ..guides import TABS


def main(backend: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explore the GRIP demos in a Magic Tabs workspace.")
    if backend is None:
        parser.add_argument("backend", choices=("qt", "tk", "appkit"))
    parser.add_argument("--tab", choices=TABS, default="overview", help="initial example")
    parser.add_argument("--mock", action="store_true", help="use offline weather")
    parser.add_argument("--smoke-seconds", type=float, metavar="N", help="quit automatically after N seconds")
    args = parser.parse_args()
    name = backend or args.backend
    if is_direct_mode():
        parser.error("Magic Tabs requires PYROLYZE_RUNTIME_MODE=transactional")
    native = "pyrolyze_qt6" if name == "qt" else f"pyrolyze_{name}"
    if find_spec("pyrolyze.magic_tabs") is None or find_spec(native) is None:
        parser.error(f"Use the workspace checkouts of PyRolyze and {native} with Magic Tabs support")
    return import_module(f".{name}", __package__).run(args)


def qt() -> int:
    return main("qt")


def tk() -> int:
    return main("tk")


def appkit() -> int:
    return main("appkit")
