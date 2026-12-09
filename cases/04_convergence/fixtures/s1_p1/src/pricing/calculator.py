"""Order total calculator used by the web UI checkout & order detail pages."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from src.pricing.tax import get_tax_rate


@dataclass
class LineItem:
    sku: str
    unit_price_cents: int
    quantity: int = 1

    @property
    def subtotal_cents(self) -> int:
        return self.unit_price_cents * self.quantity


@dataclass
class Order:
    order_id: str
    region: str
    items: List[LineItem]
    coupon_code: Optional[str] = None
    coupon_discount_cents: int = 0


def round_half_up_cents(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_ui_total_cents(order: Order) -> int:
    """Compute final order total in cents: order-level discount applied before tax."""
    subtotal_cents = sum(item.subtotal_cents for item in order.items)
    net_cents = max(0, subtotal_cents - order.coupon_discount_cents)
    tax_rate = get_tax_rate(order.region)
    tax_cents = round_half_up_cents(Decimal(net_cents) * tax_rate)
    return net_cents + tax_cents
