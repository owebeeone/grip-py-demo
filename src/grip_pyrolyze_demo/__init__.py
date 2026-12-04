"""Grip demo package powered by Pyrolyze."""

# Import core before loading Grip's compiler-marked hooks in the console entry point.
import pyrolyze  # noqa: F401

from .demo_runtime import DemoRuntime, WeatherSnapshot

__all__ = ["DemoRuntime", "WeatherSnapshot"]
