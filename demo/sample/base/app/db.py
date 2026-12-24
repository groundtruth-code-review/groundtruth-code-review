"""Stand-in for the app's encrypted database, with the same column names."""

import sqlite3


class FinanceDatabase:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row

    def connect(self):
        return self.conn

    connect_readonly = connect

    def list_categories(self, conn):
        return conn.execute("SELECT id, name FROM categories").fetchall()

    def monthly_spending(self):
        """Transfers between your own accounts are not spending."""
        return self.conn.execute(
            "SELECT SUBSTR(date, 1, 7), "
            "SUM(CASE WHEN is_transfer = 0 THEN -amount_cents ELSE 0 END) / 100 "
            "FROM transactions GROUP BY 1 ORDER BY 1"
        ).fetchall()
