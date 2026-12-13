#@pyrolyze
"""Keep the demo's page data alive across dock, split and floating presentations."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime
from types import ModuleType

from grip_pyrolyze import install_grip_session, push_grip_context
from pyrolyze.api import ComponentRef, pyrolyze
from pyrolyze.magic_tabs import (
    Applied, Arrangement, BindRequest, LayoutVariant, PaneGroup, PaneLayout, TabBinding, TabId,
    Workbench, WorkbenchView,
)
from pyrolyze.runtime import AppContextStore
from pyrolyze.windows import WindowRoot

from ..coin_scopes import CoinScopes
from ..demo_runtime import DemoRuntime
from ..grips import TabName
from ..guides import GUIDES, TABS
from ..panels import composite_panels


class TabsRuntime(DemoRuntime):
    """All six pages are mounted. The active page only selects the inspector source."""

    def __init__(self, navigate: Callable[[TabName], None]) -> None:
        super().__init__()
        self.navigate = navigate
        # One lifetime for the Coins tab, including time in the background.
        self.coins = CoinScopes(self.main_context, 1)

    def set_tab(self, tab: TabName) -> None:
        self.navigate(tab)

    def tick(self) -> None:
        if self.is_clock_visible():
            self.clock_tap.set_time(datetime.now())
        self.tick_weather()


@dataclass(frozen=True)
class Page:
    runtime: TabsRuntime
    name: TabName
    ui: ModuleType


@pyrolyze
def page_contents(page: Page) -> None:
    """Compose the original toolkit's panels without its single-page tab bar."""
    runtime = page.runtime
    guide: ComponentRef[[str]] = page.ui.example_guide
    overview: ComponentRef[[DemoRuntime]] = page.ui.overview_panel
    clock: ComponentRef[[DemoRuntime]] = page.ui.clock_panel
    calculator: ComponentRef[[DemoRuntime]] = page.ui.calculator_panel
    weather: ComponentRef[[DemoRuntime]] = page.ui.weather_panel
    coins: ComponentRef[[]] = page.ui.coin_panel
    if page.name == "overview":
        overview(runtime)
    else:
        guide(page.name)
        if page.name == "clock":
            clock(runtime)
        elif page.name == "calc":
            calculator(runtime)
        elif page.name == "weather":
            weather(runtime)
        elif page.name == "coins":
            push_grip_context(runtime.coins.name, coins)
        elif page.name == "panels":
            composite_panels(runtime, page.ui.PANEL_WIDGETS)


def _occupied_layout(node: PaneLayout, occupied: set[str]) -> PaneLayout | None:
    """Promote a sole survivor without changing the shares of neighbouring groups."""
    if isinstance(node, str):
        return node if node in occupied else None
    children = []
    weights = []
    for index, child in enumerate(node.children):
        visible = _occupied_layout(child, occupied)
        if visible is not None:
            children.append(visible)
            if node.weights:
                weights.append(node.weights[index])
    if not children:
        return None
    if len(children) == 1:
        return children[0]
    return PaneGroup(tuple(children), vertical=node.vertical, weights=tuple(weights) or None)


def _occupied_panes(state: Arrangement) -> Arrangement:
    regions = tuple(region for region in state.regions if region.tabs)
    if len(regions) == len(state.regions):
        return state
    # Keep one docking surface if every tab is floating.
    if not regions:
        regions = state.regions[:1]
    layout = _occupied_layout(state.docking_layout, {region.id for region in regions})
    return replace(state, regions=regions, layout=layout)


class DemoWorkbench(Workbench):
    """Map each existing demo name to one stable workbench tab."""

    def __init__(
        self, ui: ModuleType, page: ComponentRef[[Page]],
        graph: ComponentRef[[DemoWorkbench]], source: ComponentRef[[DemoWorkbench]],
        *, session: Session,
    ) -> None:
        titles = {"overview": "Overview", **{key: title for key, title, _, _ in GUIDES}}
        self.ids: dict[TabName, TabId] = {}

        def bind(request: BindRequest) -> TabBinding:
            name = request.descriptor
            if name == "graph":
                return TabBinding("Live Graph", graph, context=self)
            if name == "source":
                return TabBinding("Example Source", source, context=self)
            if name not in TABS:
                raise ValueError(f"Unknown example {name}")
            return TabBinding(titles[name], page, context=Page(self.runtime, name, ui))

        super().__init__(
            ("examples", "tools"), bind, allow_detach=True,
            responsive=(
                LayoutVariant("wide", PaneGroup(("examples", "tools"), weights=(3, 2)), "examples", min_width=1100),
                LayoutVariant("compact", "examples", "examples"),
            ),
        )
        self.session = session
        self.runtime = session.runtime
        for name in TABS:
            self.ids[name] = self._add(name, "examples")
        graph_id = self._add("graph", "tools")
        self._add("source", "tools")
        self.select(graph_id)
        self.navigate(session.initial)
        # The demo has a fixed tab inventory. Save only the placement profiles,
        # never the bindings, GRIP session or mounted native windows.
        self._defaults = deepcopy(self._layouts)

    def reset(self) -> None:
        def restore() -> None:
            self._layouts = deepcopy(self._defaults)
            self._floating = ()
            self._active = self.ids[self.session.initial]
            self._publish()

        self._run(restore)

    _last_state: Arrangement | None = None
    _visible: Arrangement

    def visible(self, state: Arrangement) -> Arrangement:
        # Native drags compare arrangements by identity. Use the same projection
        # for the mounted panes and hit testing, retaining floating tabs' homes.
        if state is not self._last_state:
            self._visible = _occupied_panes(state)
            self._last_state = state
        return self._visible

    @property
    def presentation(self) -> Arrangement:
        return self.visible(super().presentation)

    def _commit_placement(self, tab_id: TabId) -> Applied:
        # Workbench has no public remove-pane command. Retire unused splits
        # before the responsive profile is committed, or successive splits
        # eventually trigger compact mode even with ample space available.
        state = self._layouts.arrange(self._tabs, self._floating, tab_id, self.snapshot.revision)
        keep = {"examples", "tools", *(host.home for host in state.floating)}
        keep.update(region.id for region in state.regions if region.tabs)
        if any(region.id not in keep for region in state.regions):
            layout = _occupied_layout(state.docking_layout, keep)
            if layout is not None:
                self._layouts.split(layout)
        return super()._commit_placement(tab_id)

    def _add(self, name: str, region: str) -> TabId:
        result = self.open(name, region=region)
        if not isinstance(result, Applied):
            raise RuntimeError(result.reason)
        return result.tab_id

    def sync_active(self) -> None:
        for name, tab_id in self.ids.items():
            if tab_id == self.presentation.active:
                self.runtime.tab_tap.set(name)
                break

    def navigate(self, name: TabName) -> None:
        tab_id = self.ids[name]
        for host in self.presentation.floating:
            if host.tab.id == tab_id:
                self.request_window_close(host)
                return
        self.select(tab_id)

    def float_label(self, state: Arrangement) -> str:
        return "Dock tab" if any(item.tab.id == state.active for item in state.floating) else "Float tab"

    def toggle_float(self) -> None:
        state = self.presentation
        for item in state.floating:
            if item.tab.id == state.active:
                self.request_window_close(item)
                return
        if state.active is not None:
            self.detach(state.active)


class Session:
    """Own one GRIP session across successive workbench layouts."""

    def __init__(self, backend: str, ui: ModuleType, page: ComponentRef, graph: ComponentRef,
                 source: ComponentRef, *, mock: bool, initial: TabName,
                 on_close: Callable[[], None] | None = None) -> None:
        self.title = f"GRIP Magic Tabs · {backend}"
        self.initial = initial
        self.on_close = on_close
        self.runtime = TabsRuntime(lambda name: self.desk.navigate(name))
        try:
            if mock:
                self.runtime.set_weather_provider("mock")
            self.desk = DemoWorkbench(ui, page, graph, source, session=self)
            self.desk.sync_active()
        except BaseException:
            self.runtime.close()
            raise

    def configure(self, store: AppContextStore) -> None:
        install_grip_session(store, self.runtime.grok, main_presentation_context=self.runtime.main_context)

    def reset(self) -> None:
        self.desk.reset()


@pyrolyze
def app(session: Session, surface: ComponentRef[[Workbench, Arrangement]]) -> None:
    with WindowRoot():
        WorkbenchView(session.desk, surface)
