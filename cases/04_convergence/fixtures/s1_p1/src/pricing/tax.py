"""Tax rate lookup utilities."""

from decimal import Decimal

DEFAULT_TAX_RATE = Decimal("0.08")

STATE_TAX_RATES = {
    "CA": Decimal("0.08"),
    "NY": Decimal("0.08"),
    "TX": Decimal("0.0625"),
    "OR": Decimal("0.00"),
}


def get_tax_rate(region: str) -> Decimal:
    return STATE_TAX_RATES.get(region.upper(), DEFAULT_TAX_RATE)
