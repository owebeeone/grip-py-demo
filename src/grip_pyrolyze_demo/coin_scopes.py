#@pyrolyze
"""Independent matching contexts for the GRIP coin providers."""

from grip_core import (
    GripContext,
    MatchingContext,
    QueryBinding,
    Tap,
    create_atom_value_tap,
    create_multi_atom_value_tap,
    with_one_of,
)
from grip_pyrolyze import GRIP_CONTEXT_KEY, use_grip_app_context
from pyrolyze.api import ComponentRef, app_context_override, pyrolyze

from grip_py_demo.shared.cointaps import (
    BinanceCoinTapFactory,
    COIN_PRODUCTS,
    CoinbaseCoinTapFactory,
    MockCoinTapFactory,
)

from .grips import CoinAtomHandle, CoinGrips


_PROVIDERS = (
    ("mock", "MockCoin", MockCoinTapFactory),
    ("coinbase", "Coinbase", CoinbaseCoinTapFactory),
    ("binance", "Binance", BinanceCoinTapFactory),
)
COIN_SOURCE_LABELS = {source: label for source, label, _factory in _PROVIDERS}


@pyrolyze
def push_coin_scope(column: str, func: ComponentRef[...]) -> None:
    parent = use_grip_app_context()
    market = parent.get_grip_consumer_context().get_or_create_matching_context(f"market:{column}")
    with app_context_override[GRIP_CONTEXT_KEY](market):
        func(column=column)


def set_coin_source(tap: CoinAtomHandle | None, label: str) -> None:
    if tap is None:
        return
    for source, display in COIN_SOURCE_LABELS.items():
        if label == display:
            tap.set(source)
            return


def set_coin_product(tap: CoinAtomHandle | None, product: str) -> None:
    if tap is not None and product in COIN_PRODUCTS:
        tap.set(product)


class CoinScopes:
    grips = CoinGrips

    def __init__(self, parent: GripContext, visit: int) -> None:
        self.name = f"coins:{visit}"
        page = parent.get_or_create_child_context(self.name)
        self._page: GripContext | None = page  # The parent's named-child cache is weak.
        self.contexts: dict[str, MatchingContext] = {}
        self._taps: dict[str, tuple[Tap, ...]] = {}
        for column, product in (("A", "BTC-USD"), ("B", "ETH-USD")):
            context = page.get_or_create_matching_context(f"market:{column}")
            home = context.get_grip_home_context()
            source_tap = create_atom_value_tap(self.grips.COIN_SOURCE, initial="mock")
            product_tap = create_atom_value_tap(self.grips.COIN_PRODUCT, initial=product)
            handle_tap = create_multi_atom_value_tap({
                self.grips.COIN_SOURCE_TAP: CoinAtomHandle(source_tap),
                self.grips.COIN_PRODUCT_TAP: CoinAtomHandle(product_tap),
            })
            taps = (source_tap, product_tap, handle_tap)
            for tap in taps:
                home.register_tap(tap)
            self.contexts[column] = context
            self._taps[column] = taps
            for source, _label, factory in _PROVIDERS:
                context.add_binding(QueryBinding(
                    id=f"coin-{source}",
                    query=with_one_of(self.grips.COIN_SOURCE, source).build(),
                    tap=factory(self.grips),
                    base_score=5,
                ))

    def close(self) -> None:
        for column, context in self.contexts.items():
            for source in COIN_SOURCE_LABELS:
                context.remove_binding(f"coin-{source}")
            home = context.get_grip_home_context()
            for tap in self._taps[column]:
                home.unregister_tap(tap)
        self.contexts.clear()
        self._taps.clear()
        self._page = None
