"""
Database setup and helpers for the expense tracker.

# sqlite is perfect for a personal expense tracker - no need for postgres here
# it's fast, zero-config, and the db is just a single file you can back up easily
"""

import sqlite3
import os
from datetime import datetime
from pathlib import Path

# db lives right next to the backend code
DB_PATH = Path(__file__).parent / "expenses.db"

# all the valid categories - keep this in sync with categorizer.py
CATEGORIES = ["food", "transport", "shopping", "bills", "entertainment", "other"]


def get_connection() -> sqlite3.Connection:
    """
    Get a sqlite connection with row_factory set so we get dict-like rows.
    Each request gets its own connection - sqlite handles concurrency fine
    for a single-user app like this.
    """
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    # enable foreign keys because sqlite doesn't do that by default (annoying)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """
    Create all tables if they don't exist.
    Called on app startup so first run just works without any migration scripts.
    """
    conn = get_connection()
    cursor = conn.cursor()

    # main expenses table - one row per expense/receipt
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            vendor TEXT,
            category TEXT NOT NULL DEFAULT 'other',
            date TEXT NOT NULL,
            notes TEXT,
            receipt_image_path TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # line items from receipt OCR - linked to an expense
    # not every expense will have these, only OCR'd receipts with parseable items
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS line_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL,
            description TEXT,
            amount REAL,
            FOREIGN KEY (expense_id) REFERENCES expenses(id) ON DELETE CASCADE
        )
    """)

    # budget limits per category - simple monthly budgets
    # if no row exists for a category, there's no budget set (unlimited spending lol)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL UNIQUE,
            monthly_limit REAL NOT NULL
        )
    """)

    conn.commit()
    conn.close()
    print(f"Database initialized at {DB_PATH}")


def dict_from_row(row: sqlite3.Row) -> dict:
    """Convert a sqlite3.Row to a plain dict for JSON serialization."""
    if row is None:
        return None
    return dict(row)
