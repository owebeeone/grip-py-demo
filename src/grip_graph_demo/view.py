# fmt: off
#@pyrolyze
# fmt: on
from pyrolyze.api import ComponentRef, pyrolyze, use_state
from pyrolyze.windows import Window, WindowRoot
from pyrolyze_graph import Graph, Node

NODES = (
    Node("main", "Workspace"),
    Node("ui", "Desktop", ("main",)),
    Node("db", "Catalog", ("main",)),
    Node("tools", "Plugins", ("ui",)),
    Node("index", "Index", ("db",)),
    Node("query", "Query", ("ui", "db")),
    Node("preview", "Preview", ("tools", "query")),
)


@pyrolyze
def app(view: ComponentRef[[object, object]], layout, close, animate):
    selected, select = use_state("query")
    with WindowRoot():  # noqa: SIM117 - PyRolyze containers must nest
        with Window(
            "Graph · "
            + layout
            + " · "
            + selected
            + "   |   Drag · Scroll to zoom · Home to fit",
            width=680,
            height=520,
            on_close_requested=close,
        ):
            view(Graph(NODES, selected, layout, animate=animate, font_size=15), select)
