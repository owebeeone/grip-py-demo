"""grip-py-demo package."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .demo_runtime import DemoRuntime, WeatherSnapshot

__all__ = ["DemoRuntime", "WeatherSnapshot"]


def __getattr__(name: str) -> Any:
    # Load the app lazily so `grip_py_demo.shared` can be imported on its own.
    if name in __all__:
        from . import demo_runtime

        return getattr(demo_runtime, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
