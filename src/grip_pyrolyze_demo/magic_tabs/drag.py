"""The demo exposes eight uniquely titled tabs across all native toolkits."""

from dataclasses import dataclass

from pyrolyze.magic_tabs import Applied, Arrangement, TabId, Workbench


@dataclass
class Drag:
    state: Arrangement
    tab_id: TabId
    start: tuple[float, float]
    outside: bool = False

    @classmethod
    def begin(cls, desk: Workbench, labels: tuple[str, ...], index: int, point: tuple[float, float]):
        state = desk.presentation
        for region in state.regions:
            if tuple(tab.title for tab in region.tabs) == labels and 0 <= index < len(labels):
                return cls(state, region.tabs[index].id, point)
        return None

    def move(self, point: tuple[float, float], outside: bool) -> None:
        self.outside = outside and sum(abs(x - y) for x, y in zip(point, self.start)) >= 6

    def release(self, desk: Workbench, outside: bool) -> bool:
        if self.outside and outside and desk.presentation is self.state:
            return isinstance(desk.detach(self.tab_id), Applied)
        return False
