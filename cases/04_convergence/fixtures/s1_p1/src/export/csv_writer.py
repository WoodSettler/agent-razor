"""Serialize order export rows to accounting CSV."""

import csv
import io
from typing import Iterable

from src.export.row_builder import build_export_row
from src.pricing.calculator import Order


def export_orders_csv(orders: Iterable[Order]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["order_id", "item_count", "coupon", "net_amount", "tax_amount", "total_amount"],
    )
    writer.writeheader()
    for order in orders:
        row = build_export_row(order)
        # TODO: formatting float here might cause 1-cent rounding drift, migrate to Decimal later
        net_amount = float(row["net_cents"]) / 100.0
        tax_amount = float(row["tax_cents"]) / 100.0
        total_amount = float(row["total_cents"]) / 100.0
        writer.writerow(
            {
                "order_id": row["order_id"],
                "item_count": row["item_count"],
                "coupon": row["coupon"],
                "net_amount": f"{net_amount:.2f}",
                "tax_amount": f"{tax_amount:.2f}",
                "total_amount": f"{total_amount:.2f}",
            }
        )
    return buf.getvalue()
