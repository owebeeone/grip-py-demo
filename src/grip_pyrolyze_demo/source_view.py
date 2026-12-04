"""Resolve the real authoring and provider sources bundled with the demo."""

from ast import AsyncFunctionDef, ClassDef, FunctionDef, parse
from importlib.resources import files

from .grips import TabName


_UI_FUNCTIONS = {
    "overview": ("overview_panel", "tab_bar"),
    "clock": ("clock_panel", "clock_value", "description_editor"),
    "calc": ("calculator_panel",),
    "weather": ("weather_panel", "weather_column"),
    "coins": ("coin_panel", "coin_column", "_coin_price"),
}
_PROVIDERS = {
    "overview": (("grip_pyrolyze_demo", "guides.py", ()),),
    "clock": (
        ("grip_pyrolyze_demo", "taps.py", ("ClockTap",)),
        ("grip_pyrolyze_demo", "description.py", ()),
        ("grip_pyrolyze_demo", "editors.py", ()),
    ),
    "calc": (("grip_pyrolyze_demo", "taps.py", ("CalculatorTap", "_format_number")),),
    "weather": (
        ("grip_pyrolyze_demo", "openmeteo_taps.py", ()),
        ("grip_pyrolyze_demo", "taps.py", ("FormulaWeatherTap", "compute_weather_metrics")),
    ),
    "coins": (("grip_pyrolyze_demo", "coin_scopes.py", ()), ("grip_py_demo", "cointaps.py", ())),
}


def _source(package: str, name: str, definitions: tuple[str, ...]) -> str:
    raw_source = files(package).joinpath(name).read_text(encoding="utf-8")
    if not definitions:
        return raw_source
    lines = raw_source.splitlines()
    selected = []
    for node in parse(raw_source).body:
        if isinstance(node, (FunctionDef, AsyncFunctionDef, ClassDef)) and node.name in definitions:
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            selected.append("\n".join(lines[start - 1:node.end_lineno]))
    return "\n\n".join(selected)


def page_source(tab: TabName) -> str:
    sources = (("grip_pyrolyze_demo", "ui.py", _UI_FUNCTIONS[tab]), *_PROVIDERS[tab])
    return "\n\n".join(
        f"# {package}/{name}\n{_source(package, name, definitions)}"
        for package, name, definitions in sources
    )
