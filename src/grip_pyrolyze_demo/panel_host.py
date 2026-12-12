"""Enable composite panels on hosts with the mount and theme APIs."""

from importlib.util import find_spec

from pyrolyze.backends.mountable_engine import MountableEngine
from pyrolyze.runtime import AppContextStore


# The PyPI launcher can use earlier releases than the sibling checkouts.
PANELS_AVAILABLE = (
    find_spec("pyrolyze.runtime.authored_mounts") is not None
    and find_spec("grip_pyrolyze.appearance") is not None
)


def enable_panel_mounts(store: AppContextStore, engine: MountableEngine) -> None:
    if not PANELS_AVAILABLE:
        return

    from pyrolyze.runtime.authored_mounts import AUTHORED_MOUNT_ENGINE, AUTHORED_MOUNT_ROOT_LIMIT

    if not store.has(AUTHORED_MOUNT_ENGINE):
        store.provide(AUTHORED_MOUNT_ENGINE, engine)
    if not store.has(AUTHORED_MOUNT_ROOT_LIMIT):
        store.provide(AUTHORED_MOUNT_ROOT_LIMIT, 1)
