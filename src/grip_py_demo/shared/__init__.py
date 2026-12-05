"""Taps and constants shared by `grip_py_demo` and `grip_pyrolyze_demo`.

Nothing here imports either app's grip catalog: every tap takes the catalog
class (`DemoGrips`, `WeatherGrips` or `CoinGrips`) as an argument, so each app
passes the grips from its own registry.
"""
