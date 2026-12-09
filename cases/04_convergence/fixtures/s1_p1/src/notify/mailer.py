"""Transactional email template helpers."""


def build_receipt_subject(order_id: str) -> str:
    return f"Your receipt for order #{order_id}"


def build_receipt_body(customer_name: str, order_id: str, total_display: str) -> str:
    return (
        f"Hi {customer_name},\n\n"
        f"Thanks for your order #{order_id}. Total charged: ${total_display}.\n"
    )
