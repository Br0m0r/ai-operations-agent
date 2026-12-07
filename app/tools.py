"""The only interface between the simulated agent and business records."""

from pathlib import Path
from contextlib import closing
from typing import Any

from app.database import CUSTOMER_ID, DEFAULT_DATABASE_PATH, get_connection


def _owned_order(connection, order_id: int):
    return connection.execute(
        """SELECT orders.id AS order_id, orders.status, orders.shipping_status,
                  orders.tracking_number, products.name AS product
           FROM orders JOIN products ON products.id = orders.product_id
           WHERE orders.id = ? AND orders.customer_id = ?""",
        (order_id, CUSTOMER_ID),
    ).fetchone()


def get_order_status(order_id: int, database_path: Path = DEFAULT_DATABASE_PATH) -> dict[str, Any] | None:
    with closing(get_connection(database_path)) as connection, connection:
        row = _owned_order(connection, order_id)
        return dict(row) if row else None


def get_shipping_status(order_id: int, database_path: Path = DEFAULT_DATABASE_PATH) -> dict[str, Any] | None:
    order = get_order_status(order_id, database_path)
    if order is None:
        return None
    return {
        "order_id": order["order_id"],
        "status": order["shipping_status"],
        "tracking_number": order["tracking_number"],
    }


def create_support_ticket(
    order_id: int, description: str, database_path: Path = DEFAULT_DATABASE_PATH
) -> dict[str, Any] | None:
    description = description.strip()
    if not description:
        raise ValueError("Ticket description cannot be empty")
    with closing(get_connection(database_path)) as connection, connection:
        if _owned_order(connection, order_id) is None:
            return None
        cursor = connection.execute(
            "INSERT INTO support_tickets (order_id, customer_id, description) VALUES (?, ?, ?)",
            (order_id, CUSTOMER_ID, description),
        )
        return {
            "ticket_id": cursor.lastrowid,
            "order_id": order_id,
            "description": description,
            "status": "open",
        }
