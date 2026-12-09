"""Simple warehouse stock reservation ledger."""

from typing import Dict


class StockLedger:
    def __init__(self, initial: Dict[str, int]):
        self._stock = dict(initial)

    def reserve(self, sku: str, qty: int) -> bool:
        if self._stock.get(sku, 0) < qty:
            return False
        self._stock[sku] -= qty
        return True

    def available(self, sku: str) -> int:
        return self._stock.get(sku, 0)
