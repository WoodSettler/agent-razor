"""Build per-line accounting entries and aggregate order export totals."""

import math
from decimal import Decimal
from typing import Dict, List

from src.pricing.calculator import LineItem, Order, round_half_up_cents
from src.pricing.tax import get_tax_rate


def prorate_coupon_cents(items: List[LineItem], order_discount_cents: int) -> List[int]:
    """Allocate an order-level coupon discount across line items."""
    if order_discount_cents <= 0 or not items:
        return [0 for _ in items]

    subtotal_cents = sum(item.subtotal_cents for item in items)
    if subtotal_cents <= 0:
        return [0 for _ in items]

    allocations: List[int] = []
    for item in items:
        # Round up each item's proportional share so no item under-reports its discount.
        share = math.ceil(order_discount_cents * item.subtotal_cents / subtotal_cents)
        allocations.append(min(share, item.subtotal_cents))
    return allocations


def build_export_row(order: Order) -> Dict[str, object]:
    """Build aggregated accounting row from allocated per-line net amounts."""
    discounts = prorate_coupon_cents(order.items, order.coupon_discount_cents)
    net_cents = sum(
        item.subtotal_cents - disc for item, disc in zip(order.items, discounts)
    )
    tax_rate = get_tax_rate(order.region)
    tax_cents = round_half_up_cents(Decimal(net_cents) * tax_rate)
    total_cents = net_cents + tax_cents
    return {
        "order_id": order.order_id,
        "item_count": len(order.items),
        "coupon": order.coupon_code or "",
        "net_cents": net_cents,
        "tax_cents": tax_cents,
        "total_cents": total_cents,
    }
