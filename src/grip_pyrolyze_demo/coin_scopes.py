"""Independent matching contexts for the existing Grip coin providers."""

from grip_core import GripContext, MatchingContext, QueryBinding, create_atom_value_tap, with_one_of

from grip_py_demo.cointaps import (
    BinanceCoinTapFactory,
    COIN_PRODUCTS,
    CoinbaseCoinTapFactory,
    MockCoinTapFactory,
)
from grip_py_demo.grips import CoinGrips


_PROVIDERS = (
    ("mock", "MockCoin", MockCoinTapFactory),
    ("coinbase", "Coinbase", CoinbaseCoinTapFactory),
    ("binance", "Binance", BinanceCoinTapFactory),
)


class CoinScopes:
    products = COIN_PRODUCTS
    sources = {source: label for source, label, _factory in _PROVIDERS}
    grips = CoinGrips

    def __init__(self, parent: GripContext, visit: int) -> None:
        self.contexts: dict[str, MatchingContext] = {}
        self._source_taps = {}
        self._product_taps = {}
        for column, product in (("A", "BTC-USD"), ("B", "ETH-USD")):
            context = parent.get_or_create_matching_context(f"coins:{visit}:{column}")
            home = context.get_grip_home_context()
            source_tap = create_atom_value_tap(self.grips.COIN_SOURCE, initial="mock")
            product_tap = create_atom_value_tap(self.grips.COIN_PRODUCT, initial=product)
            home.register_tap(source_tap)
            home.register_tap(product_tap)
            self.contexts[column] = context
            self._source_taps[column] = source_tap
            self._product_taps[column] = product_tap
            for source, _label, factory in _PROVIDERS:
                context.add_binding(QueryBinding(
                    id=f"coin-{source}",
                    query=with_one_of(self.grips.COIN_SOURCE, source).build(),
                    tap=factory(self.grips),
                    base_score=5,
                ))

    def set_source(self, column: str, label: str) -> None:
        tap = self._source_taps.get(column)
        if tap is None:
            return
        for source, display in self.sources.items():
            if label == display:
                tap.set(source)
                return

    def set_product(self, column: str, product: str) -> None:
        tap = self._product_taps.get(column)
        if tap is not None and product in self.products:
            tap.set(product)

    def close(self) -> None:
        for column, context in self.contexts.items():
            for source in self.sources:
                context.remove_binding(f"coin-{source}")
            home = context.get_grip_home_context()
            home.unregister_tap(self._source_taps[column])
            home.unregister_tap(self._product_taps[column])
        self.contexts.clear()
        self._source_taps.clear()
        self._product_taps.clear()
