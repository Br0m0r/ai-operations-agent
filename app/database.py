"""SQLite setup for the fictional TechNova business data."""

import sqlite3
from contextlib import closing
from pathlib import Path

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "technova.db"
CUSTOMER_ID = 1


def get_connection(database_path: Path = DEFAULT_DATABASE_PATH) -> sqlite3.Connection:
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(database_path: Path = DEFAULT_DATABASE_PATH) -> None:
    """Create the schema and add fictional sample records once."""
    with closing(get_connection(database_path)) as connection, connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                sku TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                status TEXT NOT NULL,
                shipping_status TEXT NOT NULL,
                tracking_number TEXT
            );
            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id),
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        connection.execute(
            "INSERT OR IGNORE INTO customers (id, name, email) VALUES (1, 'Alex Morgan', 'alex@example.test')"
        )
        connection.execute(
            "INSERT OR IGNORE INTO customers (id, name, email) VALUES (2, 'Jamie Lee', 'jamie@example.test')"
        )
        connection.executemany(
            "INSERT OR IGNORE INTO products (id, name, sku) VALUES (?, ?, ?)",
            [(1, "NovaBook 14", "TN-NB14"), (2, "Pulse Buds", "TN-PB02"), (3, "Orbit Monitor", "TN-OM27")],
        )
        connection.executemany(
            """INSERT OR IGNORE INTO orders
               (id, customer_id, product_id, status, shipping_status, tracking_number)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1001, 1, 1, "processing", "label_created", None),
                (1002, 2, 2, "shipped", "in_transit", "TN-TRACK-1002"),
                (1003, 1, 3, "delivered", "delivered", "TN-TRACK-1003"),
            ],
        )
